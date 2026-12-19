"""
命令路由 - 将 Sidecar 命令分发到对应模块
"""

import os
import sys
import json
import base64
import logging
import threading
import time
import uuid
from functools import wraps
from typing import Any, Dict, Optional
from .ssdp import SSDPService, list_network_interfaces
from .protocol import dlna
from .protocol.dlna import DLNAProtocol
from .protocol.nva.service import NVAService
from .protocol.server import DLNAServer, DLNAHandler
from .renderer.mpv import MPVRenderer
from .media.parser import MediaParser
from .media.server import MediaServer
from .media.share_resolver import ShareResolver
from .media import subtitles as subtitle_tools
from .media.rules.tasks import PluginTaskRunner
from .models.device import Device
from .models.cast import CastState
from .models.session import DeviceCastSession
from .utils.config import Config, PROTOCOL_NVA
from . import params as app_params
from .security.guard import DeviceGuard
from .utils.mpv_manager import MpvManager
from .utils import ghmirror
from .utils import browser_channel
from .utils import protocol_io
from .screencast import ScreenCastManager
from .remote import RemoteControlServer
from .mirror import MirrorManager

import requests

logger = logging.getLogger("hancast.commands")


def _guess_mime(path: str) -> str:
    """按扩展名猜 MIME（手机上传的临时文件没有其它线索）。

    只用于给 SOAP 元数据一个像样的 type；猜不出就留空，投屏链路不依赖它。
    """
    import mimetypes
    mime, _ = mimetypes.guess_type(path)
    return mime or ""


def _cast_serialized(method):
    """Serialize device ownership changes and capture-error callbacks.

    Lock order: this operation lock, then a session/manager's short state lock.
    Pollers must release their own state lock before calling the handler.
    """
    @wraps(method)
    def wrapped(self, *args, **kwargs):
        with self._cast_lock:
            return method(self, *args, **kwargs)
    return wrapped


class CommandHandler:
    def _get_local_ip(self) -> str:
        """获取本机 IP（优先使用用户选定的网络接口）"""
        import socket
        iface = self.config.network_interface
        if iface:
            return iface
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except:
            return "127.0.0.1"

    def __init__(self):
        self.config = Config()
        # 后台可调参数：覆盖项要在任何服务读取参数之前载入
        app_params.load_from(self.config.settings)
        self.protocol = DLNAProtocol()
        # 把真实版本号注入 DLNA 协议层（UPnP SERVER / modelNumber 用）
        dlna.set_app_version(self.config.version)

        # MPV 管理器
        self.mpv_manager = MpvManager(self.config)
        mpv_info = self.mpv_manager.check()
        mpv_path = mpv_info.path or "mpv"
        logger.info(f"MPV status: {mpv_info.status.value}, path: {mpv_path}")
        self.renderer = MPVRenderer(path=mpv_path)

        self.media_parser = MediaParser()
        # 投本地文件走 MediaServer 的 HTTP 链接：必须用选定网卡 IP，
        # 否则多网卡/VPN 机器上电视拿到的是默认路由 IP，拉不到流
        self.media_server = MediaServer(
            lan_ip=self.config.network_interface or None)
        # 分享文本/任意页面 → 可播直链解析器（规则全部来自安装的规则包）
        self.share_resolver = ShareResolver(self.media_server, config=self.config)
        # 规则包慢操作（索引/下载）的后台任务：单执行、零队列
        self._plugin_tasks = PluginTaskRunner(self.share_resolver.plugin_mgr)
        # 异步解析任务表 {task_id: {status: pending|done|error, result?, error?, ts}}
        self._resolve_tasks: Dict[str, dict] = {}
        self._resolve_lock = threading.Lock()
        self.cast_state = CastState()

        # Shared with ScreenCastManager: ownership changes must be atomic with
        # the corresponding Play/Stop, including callbacks from capture threads.
        self._cast_lock = threading.RLock()
        # 多设备投屏会话 {device_id: DeviceCastSession}
        self.device_sessions: Dict[str, DeviceCastSession] = {}

        # 单台设备、一个 UDN、一份 /description.xml；身份内容随投屏协议切换
        self.protocol_mode = self.config.get_protocol()
        device_name = self._device_name_for(self.protocol_mode)
        self.device_usn = f"uuid:{self.config.get_usn()}"
        self.dlna_server = DLNAServer(
            friendly_name=device_name,
            usn=self.device_usn,
            ip=self._get_local_ip(),
            port=8080,
            version=self.config.version
        )
        self.dlna_server.set_command_handler(self)

        # SSDP 服务 (端口会在 _start_services 中更新)
        self.ssdp = SSDPService(
            friendly_name=device_name,
            port=8080,
            usn=self.device_usn,
            version=self.config.version,
            preferred_ip=self.config.network_interface or None,
        )
        self.ssdp.set_protocol(self.protocol_mode)

        # 设备投屏确认 (Device Guard)
        self.device_guard = DeviceGuard(self.config)
        self.device_guard._on_confirm_request = self._on_guard_confirm_request

        # 字幕内封任务 {device_id: {status, progress, message, path}}
        self._subtitle_tasks: Dict[str, dict] = {}
        # 上次运行留下的内封产物已经没有会话引用它们了，开机清掉。
        # `cleanup_cache()` 此前全仓零调用点，于是每内封一次字幕就永久多出
        # 一份「整片大小」的副本（<配置目录>/subtitle_cache/），只有用户手删才消失。
        try:
            subtitle_tools.cleanup_cache({})
        except Exception:  # noqa: BLE001 - 清缓存失败不该影响启动
            logger.debug("[Subtitles] 启动清理字幕缓存失败", exc_info=True)

        # 手机遥控器页（局域网浏览器打开；v2.4.8 起随应用常驻，无需先投屏）
        self.remote_server = RemoteControlServer(
            get_state=self._remote_sessions_state,
            action=self._remote_action,
            local_ip=self._get_local_ip,
            # 令牌从配置读回：手机端地址必须跨重启稳定，否则「加书签」是空话
            token=str(self.config.get('remote_control_token') or ''),
        )

        # 手机镜像接收（Android → 本机）：只做 adb/scrcpy 的编排，窗口由 scrcpy 自己开
        self.mirror = MirrorManager(self.config)

        # 不同协议共用同一个渲染器和协议状态，不额外起播放器；
        self.nva_service = NVAService(
            renderer=self.renderer,
            protocol=self.protocol,
            guard=self.device_guard,
            config=self.config,
            uuid=self.device_usn,
        )
        self.dlna_server.set_nva_service(
            self.nva_service if self.protocol_mode == PROTOCOL_NVA else None
        )
        # 注册命令
        self._commands: Dict[str, callable] = {
            # 设备管理
            "get_devices": self._get_devices,
            "refresh_devices": self._refresh_devices,
            "set_default_device": self._set_default_device,
            "rename_device": self._rename_device,
            "remove_device": self._remove_device,
            "add_device": self._add_device,
            "add_local_device": self._add_local_device,
            "get_manual_devices": self._get_manual_devices,
            "remove_manual_device": self._remove_manual_device,
            "hide_device": self._hide_device,
            "unhide_device": self._unhide_device,
            "get_hidden_devices": self._get_hidden_devices,

            # 投屏控制
            "start_cast": self._start_cast,
            "stop_cast": self._stop_cast,
            "get_cast_state": self._get_cast_state,
            "get_cast_url": self._get_cast_url,
            "set_volume": self._set_volume,
            "set_mute": self._set_mute,
            "pause_cast": self._pause_cast,
            "resume_cast": self._resume_cast,
            "seek_cast": self._seek_cast,

            # 媒体解析
            "parse_media": self._parse_media,
            "list_folder_media": self._list_folder_media,
            "resolve_share": self._resolve_share,
            "get_resolve_result": self._get_resolve_result,

            # 解析插件（JS 脚本包）
            "plugin_list": self._plugin_list,
            "plugin_import": self._plugin_import,
            "plugin_remove": self._plugin_remove,
            "plugin_set_rule_enabled": self._plugin_set_rule_enabled,
            "plugin_test": self._plugin_test,
            "plugin_check_updates": self._plugin_check_updates,
            "plugin_pull": self._plugin_pull,
            # 慢操作的后台任务入口（壳层轮询，见 media/rules/tasks.py）
            "plugin_task_start": self._plugin_task_start,
            "plugin_task_result": self._plugin_task_result,
            "plugin_task_cancel": self._plugin_task_cancel,

            # 规则总览（脚本包 + 声明式 JSON，两处一屏）
            "rule_inventory": self._rule_inventory,

            # 解析失败台账（按域名分类，供以后给这些站写规则）
            "failure_list": self._failure_list,
            "failure_delete": self._failure_delete,
            "failure_clear": self._failure_clear,

            # 设置
            "get_settings": self._get_settings,
            "save_settings": self._save_settings,
            "list_network_interfaces": self._list_network_interfaces,

            # 后台可调参数（改参数不用重新编译）
            "get_params": self._get_params,
            "save_params": self._save_params,

            # 浏览器通道：Rust 渲染完 WebView 后把结果送回等待中的解析线程
            "browser_result": self._browser_result,

            # 更新检查
            "check_update": self._check_update,
            "ignore_update_version": self._ignore_update_version,
            # 应用内更新的下半程：挑产物 → 下载 → 校验 → 交给壳层装
            "update_release_info": self._update_release_info,
            "update_download_start": self._update_download_start,
            "update_download_status": self._update_download_status,
            "update_download_cancel": self._update_download_cancel,
            "update_install_plan": self._update_install_plan,

            # 设备投屏确认
            "respond_cast_confirm": self._respond_cast_confirm,
            "get_guard_devices": self._get_guard_devices,
            "remove_guard_device": self._remove_guard_device,
            "set_guard_policy": self._set_guard_policy,
            "get_guard_settings": self._get_guard_settings,
            "save_guard_settings": self._save_guard_settings,

            # MPV 管理
            "check_mpv": self._check_mpv,
            "set_mpv_path": self._set_mpv_path,

            # 屏幕投屏
            "list_screen_sources": self._list_screen_sources,
            "start_screen_cast": self._start_screen_cast,
            "stop_screen_cast": self._stop_screen_cast,
            "screen_cast_status": self._screen_cast_status,
            "set_ffmpeg_path": self._set_ffmpeg_path,
            "ffmpeg_status": self._ffmpeg_status,
            "ffmpeg_download_start": self._ffmpeg_download_start,
            "ffmpeg_download_status": self._ffmpeg_download_status,

            # 手机镜像接收（Android → 本机）
            "mirror_status": self._mirror_status,
            "mirror_devices": self._mirror_devices,
            "mirror_connect": self._mirror_connect,
            "mirror_start": self._mirror_start,
            "mirror_stop": self._mirror_stop,
            "mirror_set_tool_path": self._mirror_set_tool_path,

            # 投屏失败台账 + 地址有效性预检（排错）
            "cast_failure_list": self._cast_failure_list,
            "cast_failure_clear": self._cast_failure_clear,
            "probe_url": self._probe_url,

            # 外挂字幕内封
            "subtitle_apply": self._subtitle_apply,
            "subtitle_status": self._subtitle_status,

            # 手机遥控器
            "start_remote_control": self._start_remote_control,
            "stop_remote_control": self._stop_remote_control,
            "remote_status": self._remote_status,
            "remote_update_ui": self._remote_update_ui,

            # 日志查看（排错）
            "get_logs": self._get_logs,
            "set_log_level": self._set_log_level,
            "frontend_log": self._frontend_log,

            # 日志透传（Rust 端写入 sidecar 日志，随导出日志一起可见）
            "log": self._log,
        }

        # 设置回调
        self.ssdp.set_callbacks(
            on_device_found=self._on_device_found,
            on_device_lost=self._on_device_lost,
            should_ignore_device=self._should_ignore_device
        )

        # 启动后台服务
        self._start_services()

    def _start_services(self):
        """启动 SSDP 和媒体服务器"""
        # 注册 DLNA 状态变化回调 → 推送事件到前端
        self.protocol.set_on_state_change(self._on_protocol_state_change)

        # 启动 DLNA 描述服务器
        self.dlna_server.start()

        # 更新 SSDP 的端口 (DLNA 服务器可能使用了不同的端口)
        self.ssdp._port = self.dlna_server.get_port()

        # 启动 SSDP 服务 (内部会调用 _register)
        self.ssdp.start()

        # 手动添加的设备不依赖多播：开机后按保存的地址重新抓取
        threading.Thread(target=self._restore_manual_devices,
                         daemon=True, name="manual-devices").start()

        # 启动媒体服务器
        self.media_server.start(port=self.config.media_port)

        # 连接 Protocol ↔ Renderer
        # Protocol 需要调用 Renderer 播放媒体
        # Renderer 需要回调 Protocol 更新状态
        self.protocol.set_renderer(self.renderer)
        self.renderer.set_protocol(self.protocol)

        # 注入 Device Guard → Protocol（拦截入站投屏）
        self.protocol.set_device_guard(self.device_guard)

        # 启动 DLNA 协议事件线程 (发送状态变化通知给订阅的客户端)
        self.protocol.start()

        # 启动 NVA 会话服务（小电视长连接入口），DLNA 协议下不启动
        if self.protocol_mode == PROTOCOL_NVA:
            self.nva_service.start()

        # 启动 MPV 渲染器
        self.renderer.start()
        logger.info("MPV renderer started")

        # 屏幕投屏管理器（复用 config / ssdp / session）
        self.screencast = ScreenCastManager(self)

        # 遥控器页随应用常驻：注入上传/粘贴三条后端动作，再启动服务
        self.remote_server.set_content_hooks(
            on_upload=self._remote_upload,
            on_paste=self._remote_paste,
            on_resolve_poll=self._remote_resolve_poll,
        )
        self._remote_ui = {
            "queue": [], "history": [], "play_mode": "sequential",
            "stop_after_current": False,
        }
        if self.remote_server.start(port=8899):
            self._remember_remote_token()
            logger.info(f"[Remote] 遥控器页随应用启动: {self.remote_server.url}")
        else:
            logger.warning("[Remote] 遥控器页启动失败（端口占用或 aiohttp 缺失），投屏不受影响")

    def _restore_manual_devices(self):
        """启动后重新抓取手动添加的设备（不依赖多播）"""
        for target in self.config.manual_devices:
            try:
                self.ssdp.add_device_by_target(target)
            except Exception as e:
                logger.info(f"Manual device offline, skipped: {target} ({e})")

    def execute(self, cmd: str, params: Dict[str, Any]) -> Any:
        """执行命令"""
        if cmd not in self._commands:
            raise ValueError(f"Unknown command: {cmd}")
        return self._commands[cmd](params)

    def _log(self, params: Dict[str, Any]) -> None:
        """Rust 端透传日志消息"""
        logger.info(str(params.get("msg", "")))

    def cleanup(self):
        """清理资源（退出路径，幂等）"""
        # 先关规则包任务：关闭后不再准入，迟到的提交不能把包写到退出流程之后
        self._plugin_tasks.close()
        # 结束手机镜像会话（scrcpy 是独立进程组，不显式收尸会留窗口）
        self.mirror.cleanup()
        # 停止屏幕投屏
        self.screencast.cleanup()
        # 停止所有投屏会话
        with self._cast_lock:
            sessions = list(self.device_sessions.values())
            self.device_sessions.clear()
            for session in sessions:
                session.stop()
        self.ssdp.stop()
        self.dlna_server.stop()
        self.media_server.stop()
        # 遥控器页是常驻服务，退出时要显式停，否则 aiohttp 线程会拖着进程不退出
        try:
            self.remote_server.stop()
        except Exception:
            pass
        # 先停电视端会话（会关闭长连接、清掉 B 站请求头），再关播放器
        self.nva_service.stop()
        # shutdown() 用于退出路径，幂等可重复调用；stop() 用于运行时暂停
        self.renderer.shutdown()
        self.protocol.stop_event_thread()

    def _on_device_found(self, device: Device):
        """设备发现回调"""
        # 更新 DeviceGuard 的 SSDP 缓存（用于快速识别投屏设备）
        self.device_guard.update_ssdp_cache(device.ip, {
            "udn": device.id,
            "friendly_name": device.name,
            "model_name": device.model_name,
        })

        # 发送事件到前端
        protocol_io.emit_event("device_found", device.to_dict())

    def _should_ignore_device(self, device_udn: str) -> bool:
        """检查设备是否应该被忽略（隐藏）"""
        return self.config.is_device_hidden(device_udn)

    def _on_device_lost(self, device_udn: str):
        """设备下线（byebye 或探活无应答）：前端按 id 把它从列表里摘掉"""
        protocol_io.emit_event("device_lost", {"id": device_udn})

    def _emit_event(self, event_name: str, data: dict):
        """推送事件到前端"""
        protocol_io.emit_event(event_name, data)

    def _on_protocol_state_change(self, name: str, value) -> None:
        """DLNA 状态变化回调 → 推送事件到前端"""
        # 只关心 TransportState 变化
        if name == "TransportState":
            # 映射 DLNA 状态到前端状态
            status_map = {
                "PLAYING": "playing",
                "PAUSED_PLAYBACK": "paused",
                "STOPPED": "stopped",
                "NO_MEDIA_PRESENT": "idle",
                "TRANSITIONING": "connecting",
            }
            status = status_map.get(value, value)

            # 更新 cast_state
            self.cast_state.status = status

            # 推送事件到前端
            event_data = {
                "status": status,
                "device_id": self.cast_state.device_id,
                "position": self.cast_state.position,
                "volume": self.cast_state.volume,
                "is_muted": self.cast_state.is_muted,
            }
            if self.cast_state.media:
                event_data["media"] = self.cast_state.media.to_dict()

            protocol_io.emit_event("cast_state_changed", event_data)

    # ── 设备管理 ──

    def _get_devices(self, params: dict) -> list:
        devices = self.ssdp.get_devices()
        # 过滤掉隐藏的设备
        hidden = self.config.hidden_devices
        return [d.to_dict() for d in devices if d.id not in hidden]

    def _refresh_devices(self, params: dict) -> list:
        self.ssdp.scan()
        return self._get_devices(params)

    def _set_default_device(self, params: dict) -> None:
        device_id = params["id"]
        self.config.set_default_device(device_id)
        self.config.save()

    def _rename_device(self, params: dict) -> None:
        device_id = params["id"]
        name = params["name"]
        self.ssdp.rename_device(device_id, name)

    def _remove_device(self, params: dict) -> None:
        device_id = params["id"]
        device = self.ssdp.get_device(device_id)
        self.ssdp.remove_device(device_id)
        # 手动添加的设备要一并从持久化列表摘掉，否则下次启动又冒出来
        if device:
            before = len(self.config.manual_devices)
            self.config.remove_manual_devices_for_host(device.ip)
            if len(self.config.manual_devices) != before:
                self.config.save()
                logger.info(f"Manual device entry dropped: {device.ip}")

    def _add_device(self, params: dict) -> dict:
        """手动添加设备（组播被防火墙/安全软件拦截时的兜底通道）

        params: {"address": "192.168.1.68" | "192.168.1.68:8080" | 完整 description.xml URL}
        """
        address = (params.get("address") or params.get("ip") or "").strip()
        if not address:
            raise ValueError("请输入设备 IP 或描述地址")
        device = self.ssdp.add_device_by_target(address)
        self.config.add_manual_device(address)
        self.config.save()
        return device.to_dict()

    def _add_local_device(self, params: dict) -> dict:
        """把「本机」加进设备列表，用于自己投自己

        为什么需要它：HanCast 本身既是控制端也能当接收端（DLNA 渲染端），但设备列表
        只认局域网里被 SSDP 发现的机器——本机把自己广播出去的那台会被当成「另一台设备」，
        而且多数情况下被隐藏/忽略。想让「本机 → 本机」可投，得显式按地址把自己登记进来。

        与 `_add_device` 的差别：
        - 地址是算出来的（本机 LAN IP + 自己的 DLNA 端口），不用用户填；
        - 顺手把自己写进 Device Guard 信任列表——自己投自己再弹「未知设备请求投屏」
          纯属自己吓自己；
        - 不写 manual_devices（那是给「IP 填错要能手删」的持久化兜底用的），
          本机地址每次启动按当前网卡重算，存下来反而会随 IP 变化变成死记录。
        """
        ip = self._get_local_ip()
        port = self.dlna_server.get_port()
        address = f"{ip}:{port}"
        device = self.ssdp.add_device_by_target(address)
        d = device.to_dict()

        guard = self.device_guard
        if guard is not None:
            guard.trust_device(ip, {"udn": device.udn, "friendly_name": d.get("name") or "本机"})
        logger.info(f"Local device registered for self-cast: {d.get('name')} ({address})")
        return d

    def _get_manual_devices(self, params: dict) -> list:
        return self.config.manual_devices

    def _remove_manual_device(self, params: dict) -> None:
        """把一条手动添加的地址从持久化列表里摘掉

        只删「下次开机要自动重连」的那条地址，**不动**已经发现的设备——
        `remove_device` 那条路是「删设备连带删地址」，语义相反：
        地址填错、或不想再自动连，但设备本身还想留着时，只能走这里。
        此前 `Config.remove_manual_device()` 全仓零调用点，填错的地址永久留着。
        """
        target = (params.get("target") or params.get("address") or "").strip()
        if not target:
            raise ValueError("要删除的地址不能为空")
        before = len(self.config.manual_devices)
        self.config.remove_manual_device(target)
        if len(self.config.manual_devices) == before:
            # 幂等：列表里本来就没有（可能已被 remove_device 连带删过），不报错也不落盘
            logger.debug(f"Manual device entry already absent: {target}")
            return
        self.config.save()
        logger.info(f"Manual device entry removed: {target}")

    def _hide_device(self, params: dict) -> None:
        """隐藏设备 - 加入隐藏列表，SSDP 仍能发现但不推送给前端"""
        device_id = params["id"]
        self.config.hide_device(device_id)
        self.config.save()

    def _unhide_device(self, params: dict) -> None:
        """取消隐藏设备 - 从隐藏列表移除"""
        device_id = params["id"]
        self.config.unhide_device(device_id)
        self.config.save()

    def _get_hidden_devices(self, params: dict) -> list:
        """隐藏设备列表（带可辨识信息，供界面管理与一键取消隐藏）

        配置里只存 UDN 字符串。直接把它交给界面，用户看到的是一串
        `uuid:9870173c-…`，既不知道该恢复哪台、也不知道那是不是本机自己
        （本机作为渲染端会被自己的 SSDP 发现，隐藏它是正常状态），
        所以这里按 UDN 回查发现表补名字与在离线。
        隐藏过的设备此刻未必在线（甚至可能已报废），查不到就退回 UDN 尾段。
        """
        self_usn = (self.config.get_usn() or "").strip()
        self_udn = f"uuid:{self_usn}"          # 与 :107 的 device_usn 同一算法
        out = []
        for udn in self.config.hidden_devices:
            device = self.ssdp.get_device(udn)
            if device:
                out.append({
                    "udn": udn,
                    "name": device.display_name,
                    "ip": device.ip,
                    "device_type": device.device_type,
                    "online": device.status != "offline",
                })
            else:
                out.append({
                    "udn": udn,
                    "name": udn.split(":")[-1][:8],
                    "ip": "",
                    "device_type": "unknown",
                    "online": False,
                })
            # is_self：这台就是本程序自己的渲染端。界面上要标出来，
            # 否则用户把它恢复出来会看见「HanCast 投给 HanCast」而以为出了 bug
            out[-1]["is_self"] = udn in (self_usn, self_udn)
        return out

    # ── 投屏控制 ──

    @_cast_serialized
    def _get_or_create_session(self, device_id: str,
                               owner: str = "media") -> DeviceCastSession:
        """A screen session owns a distinct instance, never the media instance."""
        existing = self.device_sessions.get(device_id)
        if existing is not None and existing.owner == owner:
            live = self.ssdp.get_device(device_id)
            if live and live.location != existing.device.location:
                existing.refresh_device(live)
            return existing

        device = self.ssdp.get_device(device_id)
        if not device:
            raise ValueError(f"Device not found: {device_id}")
        session = DeviceCastSession(device, self.media_server)
        session.owner = owner
        session.set_poll_callback(self._on_session_event)
        if existing is not None:
            existing.stop_poll()
        self.device_sessions[device_id] = session
        logger.info(f"Created cast session for device: {device.display_name}")
        return session

    @_cast_serialized
    def _on_session_event(self, origin: DeviceCastSession,
                          event_type: str, generation) -> None:
        """Ignore callbacks from a retired instance or an earlier play/poll."""
        device_id = origin.device_id
        session = self.device_sessions.get(device_id)
        if session is not origin or not origin.is_current_poll(generation):
            return

        if event_type == "device_unreachable":
            # 轮询线程已判定设备失联：释放会话，前端才不会停在「正在投屏」
            self.device_sessions.pop(device_id, None)
            self.screencast.release_session(session)
            if self.cast_state.device_id == device_id:
                self.cast_state.status = "idle"
                self.cast_state.device_id = None

        state = session.cast_state
        event_data = {
            "status": state.status,
            "device_id": device_id,
            "position": state.position,
            "duration": state.duration,
            "volume": state.volume,
            "is_muted": state.is_muted,
        }
        if state.media:
            event_data["media"] = state.media.to_dict()

        protocol_io.emit_event("cast_state_changed", event_data)

    @_cast_serialized
    def _start_cast(self, params: dict) -> None:
        device_id = params["device_id"]
        media_uri = params["media_uri"]
        mime_type = str(params.get("mime_type") or "").strip()  # 可选，前端传入（可能是 null）
        # 可选标题：手机相册上传的文件落地后是个哈希文件名，直接拿来当标题电视上很难看，
        # 所以调用方（遥控器上传）传原始文件名进来，这里塞进媒体元数据。
        title_override = str(params.get("title") or "").strip()
        # Replacing this TV's screen stream also releases FFmpeg/HLS. A browser
        # screen share or another TV's stream is independent and stays running.
        self.screencast.stop_for_device(device_id)

        # 如果是本地文件，通过媒体服务器提供 HTTP 访问
        if not media_uri.startswith("http"):
            media_uri = self.media_server.serve_file(media_uri)

        # 获取或创建设备会话（每个设备独立的 DLNAProtocol 实例）
        session = self._get_or_create_session(device_id)
        # 标题覆盖：session.play() 会读 cast_state.media.title 拼 DIDL，先把它设好再播
        if title_override:
            from .models.media import MediaInfo
            session.cast_state.media = MediaInfo(
                media_type="url", uri=media_uri, title=title_override,
                mime_type=mime_type)
        try:
            session.play(media_uri, mime_type, self.renderer.get_recast_duration(media_uri))
        except Exception as e:
            # 具体动作失败（set_uri/play/media_ready）已在 dlna._send_action 里记过，
            # 这里只兜「动作之外」的意外（会话创建、媒体服务器、元数据构造）
            from .media import cast_failures
            cast_failures.record(
                device_id, getattr(session.device, "display_name", ""), "cast",
                f"{type(e).__name__}: {e}", media_uri)
            raise

        # 立即推送初始 cast_state_changed 事件到前端
        # 前端依赖此事件识别活跃投屏会话；若仅靠 polling 回调，
        # 首次 poll 可能返回 00:00:00（设备未就绪），前端无法识别会话
        state = session.cast_state
        event_data = {
            "status": state.status,
            "device_id": device_id,
            "position": state.position,
            "duration": state.duration,
            "volume": state.volume,
            "is_muted": state.is_muted,
        }
        if state.media:
            event_data["media"] = state.media.to_dict()

        protocol_io.emit_event("cast_state_changed", event_data)

        # 同时更新全局 cast_state（兼容旧前端）
        self.cast_state.status = "playing"
        self.cast_state.device_id = device_id

    @_cast_serialized
    def _stop_cast(self, params: dict,
                   expected_session: Optional[DeviceCastSession] = None) -> dict:
        """停止投屏（幂等）。

        先摘会话再发 SOAP Stop：设备关机/切源/掉线时 Stop 必然抛错，若让它
        冒泡到命令循环，会话永远留在 device_sessions 里，用户点多少次都停不掉。

        反过来，本地会话释放了并不等于电视真的停了：`control_failed` 必须一路
        传到前端，否则「界面关了、电视还在播」会被当成一次成功的停止。
        """
        device_id = params.get("device_id")
        targets = [device_id] if device_id else list(self.device_sessions.keys())
        failed = []
        reasons = {}
        stopped = []
        for did in targets:
            session = self.device_sessions.get(did)
            if session is None or (expected_session is not None and
                                   session is not expected_session):
                continue
            self.device_sessions.pop(did)
            stopped.append(did)
            # Detach only the capture owned by this exact instance. This hook
            # never sends SOAP Stop, so screen.stop -> stop_cast cannot recurse.
            self.screencast.release_session(session)
            if not session.stop():
                failed.append(did)
                reasons[did] = session.stop_error or "停止指令未送达"
                logger.error(
                    f"Cast stopped locally but device {did} did not confirm: "
                    f"{reasons[did]}")
            self._emit_session_state(did, session.cast_state)

        if not self.device_sessions or self.cast_state.device_id in stopped:
            self.cast_state.status = "idle"
            self.cast_state.device_id = None
        return {"ok": True, "stopped": stopped, "control_failed": failed,
                "reasons": reasons}

    def _emit_session_state(self, device_id: str, state) -> None:
        event_data = {
            "status": state.status,
            "device_id": device_id,
            "position": state.position,
            "duration": state.duration,
            "volume": state.volume,
            "is_muted": state.is_muted,
        }
        if state.media:
            event_data["media"] = state.media.to_dict()
        protocol_io.emit_event("cast_state_changed", event_data)

    @_cast_serialized
    def _pause_cast(self, params: dict) -> None:
        device_id = params.get("device_id")
        if device_id and device_id in self.device_sessions:
            self.device_sessions[device_id].pause()
        else:
            self.protocol.pause()
            self.cast_state.status = "paused"

    @_cast_serialized
    def _resume_cast(self, params: dict) -> None:
        device_id = params.get("device_id")
        if device_id and device_id in self.device_sessions:
            self.device_sessions[device_id].resume()
        else:
            self.protocol.play()
            self.cast_state.status = "playing"

    @_cast_serialized
    def _seek_cast(self, params: dict) -> None:
        position = params["position"]  # HH:MM:SS 格式
        device_id = params.get("device_id")
        if device_id and device_id in self.device_sessions:
            self.device_sessions[device_id].seek(position)
        else:
            self.protocol.seek(position)

    @_cast_serialized
    def _get_cast_state(self, params: dict) -> dict:
        device_id = params.get("device_id")
        if device_id and device_id in self.device_sessions:
            return self.device_sessions[device_id].get_state()
        # 返回所有设备的状态
        return {
            "sessions": {did: s.get_state() for did, s in self.device_sessions.items()},
            "current": self.cast_state.to_dict(),
        }

    @_cast_serialized
    def _get_cast_url(self, params: dict) -> dict:
        """获取当前投屏元素的 URL 信息"""
        device_id = params.get("device_id")
        if device_id and device_id in self.device_sessions:
            return self.device_sessions[device_id].get_cast_info()
        transport = self.protocol.get_state_transport_state()
        url = self.protocol.get_state_url() if transport in ('PLAYING', 'PAUSED_PLAYBACK') else ''
        title = self.protocol.get_state_title()
        duration = self.protocol.get_state_duration()
        position = self.protocol.get_state_position()
        return {
            "url": url or "",
            "title": title or "",
            "duration": duration or "00:00:00",
            "position": position or "00:00:00",
            "status": transport or "STOPPED",
            # 托盘每秒取一次快照，顺带把协议带上，避免再开一条 get_settings IPC
            "protocol": self.config.get_protocol(),
        }

    @_cast_serialized
    def _set_volume(self, params: dict) -> int:
        volume = params["volume"]
        device_id = params.get("device_id")
        if device_id and device_id in self.device_sessions:
            return self.device_sessions[device_id].set_volume(volume)
        self.protocol.set_volume(volume)
        self.cast_state.volume = volume
        return volume

    @_cast_serialized
    def _set_mute(self, params: dict) -> None:
        muted = params["muted"]
        device_id = params.get("device_id")
        if device_id and device_id in self.device_sessions:
            self.device_sessions[device_id].set_mute(muted)
        else:
            self.protocol.set_mute(muted)
            self.cast_state.is_muted = muted

    # ── 外挂字幕内封 ──

    @staticmethod
    def _hms_to_seconds(text: str) -> float:
        try:
            parts = [float(x) for x in str(text).split(":")]
        except (TypeError, ValueError):
            return 0.0
        if len(parts) == 3:
            return parts[0] * 3600 + parts[1] * 60 + parts[2]
        if len(parts) == 2:
            return parts[0] * 60 + parts[1]
        return parts[0] if parts else 0.0

    def _session_local_path(self, session) -> Optional[str]:
        """从会话的播放地址反查本机文件路径（只支持本地文件，网络流不 remux）"""
        media = session.cast_state.media
        uri = getattr(media, "uri", "") if media else ""
        if not uri:
            return None
        if uri.startswith("http://") or uri.startswith("https://"):
            from urllib.parse import urlparse
            path = urlparse(uri).path
            if path.startswith("/media/"):
                return self.media_server._served.get(path)
            return None
        return uri if os.path.isfile(uri) else None

    def _subtitle_apply(self, params: dict) -> dict:
        device_id = params.get("device_id")
        subtitle_path = params.get("subtitle_path", "")
        if not device_id:
            raise ValueError("缺少 device_id")
        session = self.device_sessions.get(device_id)
        if session is None:
            raise ValueError("这台设备当前没有投屏会话，先投一个本地视频再挂字幕")
        video_path = self._session_local_path(session)
        if not video_path:
            raise ValueError("当前播放的不是本地文件（或已失效），无法内封字幕")

        prev = self._subtitle_tasks.get(device_id)
        if prev and prev.get("status") == "running":
            raise ValueError("上一件字幕任务还在进行中，请稍等")

        duration = self._hms_to_seconds(session.cast_state.duration)
        task = {"status": "running", "progress": 0.0, "message": "",
                "path": "", "subtitle": subtitle_path, "ts": time.time()}
        self._subtitle_tasks[device_id] = task

        def _progress(pct: float):
            task["progress"] = round(pct, 1)

        def _run():
            try:
                out_path = subtitle_tools.remux(video_path, subtitle_path, duration, _progress)
                task["path"] = out_path
                # 用新文件重投同一台电视，并从原进度接着放
                ext = os.path.splitext(out_path)[1].lower()
                mime = "video/mp4" if ext == ".mp4" else "video/x-matroska"
                pos = session.cast_state.position
                with self._cast_lock:
                    self._start_cast({"device_id": device_id,
                                      "media_uri": out_path, "mime_type": mime})
                new_session = self.device_sessions.get(device_id)
                if new_session is not None and pos and pos != "00:00:00":
                    try:
                        new_session.seek(pos)
                    except Exception as e:
                        logger.warning(f"[Subtitles] 重投后跳回原进度失败: {e}")
                task["status"] = "done"
                task["progress"] = 100.0
            except Exception as e:
                logger.warning(f"[Subtitles] 内封失败: {e}")
                task["status"] = "error"
                task["message"] = str(e)

        threading.Thread(target=_run, name="hancast-subtitle", daemon=True).start()
        return {"ok": True, "status": "running"}

    def _subtitle_status(self, params: dict) -> dict:
        device_id = params.get("device_id")
        task = self._subtitle_tasks.get(device_id) if device_id else None
        if not task:
            return {"status": "idle", "progress": 0.0, "message": "", "path": ""}
        return dict(task)

    # ── 手机遥控器 ──

    def _remote_sessions_state(self) -> dict:
        """给遥控器页的状态快照：聚焦设备 + 全量设备 + 会话 + 队列/历史/播完即停。

        页面在这个接口上一次拿齐要显示的东西：会话（含封面缩略图）、**局域网全部设备**
        （`devices`，不只是有会话的）、聚焦、播放队列（标题+当前项）、投屏历史、
        「播完即停」开关、播放模式。所有 UI 状态都由前端推给一个内存镜像
        （`_remote_ui`），没有会话时页面也能显示队列/历史。

        v2.4.11 起页面改成**手动刷新**（点 ⟳ 才拉一次），不再每秒轮询。
        """
        sessions = []
        # 遥控器页的读取在 aiohttp 线程里，而增删发生在 `_cast_lock` 下的投屏线程；
        # 直接迭代原字典会在「停止投屏恰好同时」抛
        # ``RuntimeError: dictionary changed size during iteration``，被
        # `_handle_state` 吞成 `{"session": null}`——手机页面于是间歇显示「没有投屏」。
        # `dict(...)` 是单条 C 指令（持 GIL，不释放），拿到的是原子快照；
        # 这里故意不抢 `_cast_lock`：`_start_cast` 持锁期间在发 SOAP（可达数秒），
        # 抢锁会把手机页整页卡住。
        session_snapshot = dict(self.device_sessions)
        for did, s in session_snapshot.items():
            st = s.cast_state
            sessions.append({
                "device_id": did,
                "device_name": getattr(s.device, "display_name", "") or did,
                "status": st.status,
                "position": st.position,
                "duration": st.duration,
                "volume": st.volume,
                "is_muted": st.is_muted,
                "title": (st.media.title if st.media else "") or "",
                "thumbnail": (st.media.thumbnail if st.media else None) or None,
            })
        # 局域网里的**全部**已知设备，而不只是「正在投的那几台会话」。
        # 用户反馈「手机控制页面无法准确列出局域网设备」：之前下拉只吃 sessions，
        # 没在投的电视在手机上根本看不见、也就选不了，而电脑端明明列着它们。
        by_id = {s["device_id"]: s for s in sessions}
        devices = []
        hidden = set(self.config.hidden_devices or [])
        for d in self.ssdp.get_devices():
            if d.id in hidden:
                continue
            s = by_id.pop(d.id, None)
            devices.append({
                "device_id": d.id,
                "device_name": d.display_name or d.id,
                "ip": d.ip,
                "online": True,
                "session_status": s["status"] if s else "",
                "title": (s["title"] if s else "") or "",
            })
        # 反方向的缺口：会话还在（设备掉线了但仍在投），SSDP 列表里已经没有它
        for s in by_id.values():
            devices.append({
                "device_id": s["device_id"],
                "device_name": s["device_name"],
                "ip": "",
                "online": False,
                "session_status": s["status"],
                "title": s["title"],
            })
        focus = self.cast_state.device_id
        known_ids = {x["device_id"] for x in devices}
        if focus not in known_ids:
            focus = devices[0]["device_id"] if devices else None
        current = next((x for x in sessions if x["device_id"] == focus), None)
        ui = getattr(self, "_remote_ui", {}) or {}
        return {
            "session": current,
            "sessions": sessions,
            "devices": devices,
            "focus": focus,
            "queue": ui.get("queue") or [],
            "play_mode": ui.get("play_mode") or "sequential",
            "stop_after_current": bool(ui.get("stop_after_current")),
            "history": ui.get("history") or [],
        }

    def _remote_update_ui(self, params: dict) -> dict:
        """前端把队列/历史/播放模式等 UI 状态同步进内存镜像。

        这些状态本在前端 Pinia/localStorage 里（队列、历史、播放模式），后端原本
        看不到；遥控器页在手机上打开时需要一个后端可读的副本，所以前端每次改动
        调一次本命令把快照推过来。只存内存、不落盘——权威数据仍在前端。
        """
        ui = getattr(self, "_remote_ui", None)
        if ui is None:
            ui = {}
            self._remote_ui = ui
        for k in ("queue", "history", "play_mode", "stop_after_current"):
            if k in params:
                ui[k] = params[k]
        return {"ok": True}

    @staticmethod
    def _hms(seconds: int) -> str:
        seconds = max(0, int(seconds))
        return f"{seconds // 3600:02d}:{(seconds % 3600) // 60:02d}:{seconds % 60:02d}"

    def _remote_action(self, action: str, value) -> dict:
        """遥控器页发来的控制指令 → 复用既有投屏命令（都已串行化）。

        `next`/`prev`/`mode`/`stop_after`/`focus_device`/`load_folder` 这几条改的是
        **前端权威状态**（队列在 Pinia/localStorage），后端只把它们打成事件回推给壳层：
        前端收到 `remote_command` 事件后执行真正的切集/改模式。后端不试图复制一套队列逻辑。

        另有 `refresh_devices`：页面手动刷新时重扫局域网（v2.4.11 起页面不再自动轮询）。
        """
        state = self._remote_sessions_state()
        # cast_state.device_id 是**权威**聚焦点（`focus_device` 指令写的就是它），
        # state["focus"] 只是页面显示用的兜底（它不在设备表里时会退到第一台）——
        # 反过来用会让「正在控制的那台」被设备表里的第一台盖掉。
        did = self.cast_state.device_id or state.get("focus")
        # 手动刷新：重扫局域网（只发起 M-SEARCH，不等结果；页面过一两秒再拉一次状态）。
        # 页面不再每秒轮询，设备列表的变化就靠这个动作带过来。
        if action == "refresh_devices":
            self.ssdp.scan()
            return {"action": action, "scanning": True}
        # 需要转给前端处理的动作：只回推事件，不在后端改动
        if action in ("next", "prev", "mode", "stop_after", "cast_history", "load_folder"):
            protocol_io.emit_event("remote_command", {"action": action, "value": value,
                                                      "device_id": did})
            return {"action": action, "device_id": did, "delegated": True}
        if action == "focus_device":
            # 切聚焦：cast_state.device_id 记为当前控制目标。
            # 认的是「已知设备」而不是「有会话的设备」——没在投的电视也要能选，
            # 否则手机上永远只能控制那几台已经在投的。
            known = {x["device_id"] for x in (state.get("devices") or [])}
            if value and value in known:
                self.cast_state.device_id = value
            return {"action": action, "device_id": value}
        if action == "play":
            self._resume_cast({"device_id": did})
        elif action == "pause":
            self._pause_cast({"device_id": did})
        elif action == "stop":
            return self._stop_cast({"device_id": did} if did else {})
        elif action == "seek":
            pos = value
            if isinstance(pos, (int, float)):
                pos = self._hms(int(pos))
            self._seek_cast({"device_id": did, "position": str(pos)})
        elif action == "volume":
            self._set_volume({"device_id": did, "volume": max(0, min(100, int(value)))})
        elif action == "mute":
            self._set_mute({"device_id": did, "muted": bool(value)})
        else:
            raise ValueError(f"未知的遥控指令: {action}")
        return {"action": action, "device_id": did}

    def _remote_upload(self, tmp_path: str, filename: str) -> dict:
        """手机相册上传落地后的处理：把临时文件交给媒体服务器并按当前聚焦设备投出去。

        不走 parse_file（本地文件路径在电脑上、直接 serve_file 即可），但要用原文件名
        当标题。投到当前聚焦设备；没有聚焦设备就报错让用户在电脑端先起一次投屏。
        """
        state = self._remote_sessions_state()
        did = self.cast_state.device_id or state.get("focus")
        if not did:
            raise ValueError("当前没有可控制的设备，请先在电脑端投一次或添加设备")
        title = os.path.splitext(filename)[0] or filename
        self._start_cast({
            "device_id": did,
            "media_uri": tmp_path,   # 本地路径 → _start_cast 内部走 media_server.serve_file
            "mime_type": _guess_mime(tmp_path),
            "title": title,
        })
        return {"ok": True, "title": title, "device_id": did}

    def _remote_paste(self, text: str) -> dict:
        """遥控器页粘贴链接/分享口令 → 起后台解析任务（复用 _spawn_resolve_task）"""
        return self._spawn_resolve_task(text)

    def _remote_resolve_poll(self, task_id: str) -> dict:
        """轮询解析任务；完成时把结果投给当前聚焦设备。"""
        entry = self._get_resolve_result({"task_id": task_id})
        status = entry.get("status")
        if status == "done":
            result = entry.get("result") or {}
            media = result.get("media") or result
            uri = media.get("uri") if isinstance(media, dict) else None
            if not uri:
                return {"status": "error", "error": "解析结果没有可播地址"}
            state = self._remote_sessions_state()
            did = self.cast_state.device_id or state.get("focus")
            if not did:
                return {"status": "error", "error": "当前没有可控制的设备"}
            self._start_cast({
                "device_id": did,
                "media_uri": uri,
                "mime_type": (media.get("mime_type") if isinstance(media, dict) else "") or "",
                "title": (media.get("title") if isinstance(media, dict) else "") or "",
            })
            return {"status": "done", "result": media}
        return entry

    def _start_remote_control(self, params: dict) -> dict:
        if not self.remote_server.running:
            if not self.remote_server.start(port=8899):
                raise RuntimeError("遥控器页启动失败（端口被占用？）")
            self._remember_remote_token()
        return {"ok": True, "url": self.remote_server.url, "port": self.remote_server.port}

    def _remember_remote_token(self) -> None:
        """把本次生成的遥控器令牌落盘，下次启动原样读回来。

        令牌只在首次启动（配置里还没有）时生成，之后一直复用；每次启动都换的话，
        用户昨天加的书签今天就 404，而界面还写着「地址固定不变」。
        """
        token = self.remote_server.token
        if not token or token == self.config.get('remote_control_token'):
            return
        self.config.set('remote_control_token', token)
        self.config.save()

    def _stop_remote_control(self, params: dict) -> dict:
        self.remote_server.stop()
        return {"ok": True}

    def _remote_status(self, params: dict) -> dict:
        return {"running": self.remote_server.running, "url": self.remote_server.url,
                "port": self.remote_server.port}

    # ── 媒体解析 ──

    def _parse_media(self, params: dict) -> dict:
        media_type = params["type"]
        if media_type == "file":
            info = self.media_parser.parse_file(params["path"])
        else:
            info = self.media_parser.parse_url(params["url"])
        return info.to_dict()

    def _list_folder_media(self, params: dict) -> dict:
        """列出文件夹里的媒体文件（投文件夹 / 播放队列的后端）。

        只返回清单不探时长，避免上百集的目录串行 ffprobe 把界面卡死；
        正文里的自然排序（第2集 在 第10集 前）见 `MediaParser.list_folder`。
        """
        folder = str(params.get("path") or "").strip()
        if not folder:
            raise ValueError("文件夹路径为空")
        return self.media_parser.list_folder(folder)

    def _resolve_share(self, params: dict) -> dict:
        """从任意粘贴文本（分享口令/短链/网页/直链）解析可播放媒体。

        解析含多次外网请求（最长 25s），放后台线程执行：命令循环立即返回
        task_id，前端轮询 get_resolve_result。否则会卡住投屏状态轮询等命令。
        """
        text = params.get("text") or params.get("url") or ""
        if not text.strip():
            raise ValueError("粘贴内容为空")
        return self._spawn_resolve_task(text, str(params.get("quality") or ""))

    def _spawn_resolve_task(self, text: str, quality: str = "") -> dict:
        """解析任务排队 + 后台执行；resolve_share 与 plugin_test 共用"""
        with self._resolve_lock:
            # 清理过期完成任务（10 分钟）
            now = time.time()
            for tid in [t for t, e in self._resolve_tasks.items()
                        if e["status"] != "pending" and now - e.get("ts", now) > 600]:
                del self._resolve_tasks[tid]
            pending = sum(1 for e in self._resolve_tasks.values()
                          if e["status"] == "pending")
            if pending >= 3:
                raise ValueError("已有 3 个解析任务进行中，请稍后再试")

            task_id = uuid.uuid4().hex[:12]
            self._resolve_tasks[task_id] = {"status": "pending", "ts": time.time()}

        def _run():
            try:
                result = self.share_resolver.resolve(text, quality)
                done = {"status": "done", "result": result, "ts": time.time()}
            except Exception as e:
                logger.info(f"分享解析失败: {e}")
                done = {"status": "error", "error": str(e), "ts": time.time()}
            with self._resolve_lock:
                # 任务可能已被清理（超期/重启），写入前先确认还在
                if task_id in self._resolve_tasks:
                    self._resolve_tasks[task_id] = done

        threading.Thread(target=_run, name=f"RESOLVE_{task_id}", daemon=True).start()
        return {"task_id": task_id, "status": "pending"}

    def _get_resolve_result(self, params: dict) -> dict:
        task_id = params.get("task_id") or ""
        with self._resolve_lock:
            entry = self._resolve_tasks.get(task_id)
            if entry is None:
                raise ValueError("解析任务不存在或已过期")
            return dict(entry)

    # ── 解析插件（JS 脚本包） ──

    def _plugin_list(self, params: dict) -> dict:
        mgr = self.share_resolver.plugin_mgr
        mgr.refresh()
        return {"plugins": mgr.list_info()}

    def _rule_inventory(self, params: dict) -> dict:
        """两种来源的规则一处列全（脚本包 / 声明式 JSON）"""
        return self.share_resolver.rule_inventory()

    # ── 解析失败台账 ──

    def _failure_list(self, params: dict) -> dict:
        from .media import failures
        return failures.snapshot()

    def _failure_delete(self, params: dict) -> dict:
        from .media import failures
        removed = failures.delete(str(params.get("host") or ""),
                                  str(params.get("url") or ""))
        return {"removed": removed, **failures.snapshot()}

    def _failure_clear(self, params: dict) -> dict:
        from .media import failures
        return {"removed": failures.clear(), **failures.snapshot()}

    # ── 投屏失败台账 + 地址有效性预检 ──

    def _cast_failure_list(self, params: dict) -> dict:
        from .media import cast_failures
        return cast_failures.snapshot()

    def _cast_failure_clear(self, params: dict) -> dict:
        from .media import cast_failures
        return {"removed": cast_failures.clear(), **cast_failures.snapshot()}

    def _probe_url(self, params: dict) -> dict:
        """1 秒预算探一次地址是否还活着（历史条目重投前的预检）

        只用 HEAD + Range 取首字节：抖音这类直链几小时就过期，让用户点了才发现
        死链不如提前把条目灰掉。任何异常都当「探不动」，绝不抛给上层。
        """
        url = str(params.get("url") or "").strip()
        if not url.lower().startswith(("http://", "https://")):
            return {"ok": False, "status": 0, "ms": 0, "error": "不是 http(s) 地址"}
        try:
            budget = float(params.get("timeout") or 1.0)
        except (TypeError, ValueError):
            budget = 1.0
        budget = min(max(budget, 0.3), 5.0)
        from .utils import httpclient
        started = time.time()
        session = httpclient.make_session()
        resp = None
        try:
            try:
                resp = session.head(url, timeout=budget, allow_redirects=True,
                                    headers={"Range": "bytes=0-0"})
            except Exception:
                resp = None
            # 有些 CDN 不给 HEAD（405/501/空 Content-Length），退回区段 GET 取一个字节
            if resp is None or resp.status_code in (405, 501) or not resp.headers.get("Content-Length"):
                if resp is not None:
                    resp.close()
                resp = session.get(url, timeout=budget, allow_redirects=True, stream=True,
                                   headers={"Range": "bytes=0-0"})
                try:
                    next(iter(resp.iter_content(1)), b"")
                finally:
                    resp.close()
            ms = int((time.time() - started) * 1000)
            ok = 200 <= resp.status_code < 400
            return {"ok": ok, "status": resp.status_code, "ms": ms,
                    "final_url": str(getattr(resp, "url", url) or url)}
        except Exception as e:
            ms = int((time.time() - started) * 1000)
            return {"ok": False, "status": 0, "ms": ms, "error": f"{type(e).__name__}: {e}"}
        finally:
            # 历史面板一次开就是三条并发探活，会话/响应不关就是 curl 句柄与
            # 套接字长在进程里：用得越久泄漏越多（curl_cffi 的 session 不是 GC 就收）。
            if resp is not None:
                try:
                    resp.close()
                except Exception:  # noqa: BLE001
                    pass
            try:
                session.close()
            except Exception:  # noqa: BLE001
                pass

    def _plugin_check_updates(self, params: dict) -> dict:
        """对照官方索引看哪些包有新版本，顺带列出索引里还没装的包

        GUI 走 plugin_task_start（后台任务）；这条同步入口留给直接喂
        stdin 的验收脚本，与任务共用同一份准入，不会和安装交叉。
        """
        with self._plugin_tasks.synchronous():
            mgr = self.share_resolver.plugin_mgr
            mgr.refresh()
            return mgr.check_updates(str(params.get("index_url") or ""))

    def _plugin_pull(self, params: dict) -> dict:
        """按索引（或包自带 update_url）下载安装一个包，sha256 校验不过不落盘

        回 {"plugins": 全量清单}，与 import/remove 一致——前端拿它直接刷新列表。
        """
        with self._plugin_tasks.synchronous():
            mgr = self.share_resolver.plugin_mgr
            name = str(params.get("name") or "")
            if not name:
                raise ValueError("缺少包名")
            mgr.pull(name, str(params.get("url") or ""))
            return {"plugins": mgr.list_info()}

    def _plugin_import(self, params: dict) -> dict:
        """导入插件包。来源三选一：path（本机 zip）/ data_base64（拖拽）/ url"""
        with self._plugin_tasks.synchronous():
            mgr = self.share_resolver.plugin_mgr
            if params.get("path"):
                with open(params["path"], "rb") as f:
                    data = f.read()
                mgr.import_zip_bytes(data)
            elif params.get("data_base64"):
                mgr.import_zip_bytes(base64.b64decode(params["data_base64"]))
            elif params.get("url"):
                mgr.import_url(params["url"])
            else:
                raise ValueError("需要 path / data_base64 / url 之一")
            return {"plugins": mgr.list_info()}

    # ── 规则包慢操作的任务化入口 ────────────────────────────────
    # 索引/下载在串行命令通道里能把停止投屏、投屏确认一起卡住，而壳层 60s
    # 超时只是「不再等这条响应」，后端照样会装完——用户看到失败、包却悄悄换了。
    # 这三条把执行挪到后台，壳层改成轮询，响应窗口与执行时长就此解耦。

    def _plugin_task_start(self, params: dict) -> dict:
        return self._plugin_tasks.start(
            str(params.get("operation") or ""), params.get("params") or {})

    def _plugin_task_result(self, params: dict) -> dict:
        return self._plugin_tasks.result(str(params.get("task_id") or ""))

    def _plugin_task_cancel(self, params: dict) -> dict:
        return self._plugin_tasks.cancel(str(params.get("task_id") or ""))

    def _plugin_remove(self, params: dict) -> dict:
        with self._plugin_tasks.synchronous():
            self.share_resolver.plugin_mgr.remove(params["name"])
            return {"plugins": self.share_resolver.plugin_mgr.list_info()}

    def _plugin_set_rule_enabled(self, params: dict) -> dict:
        with self._plugin_tasks.synchronous():
            self.share_resolver.plugin_mgr.set_rule_enabled(
                params["plugin"], params["rule"], bool(params.get("enabled")))
            return {"plugins": self.share_resolver.plugin_mgr.list_info()}

    def _plugin_test(self, params: dict) -> dict:
        """用真实解析管线试跑一段粘贴内容（结果经 get_resolve_result 轮询）"""
        self.share_resolver.plugin_mgr.get(params.get("plugin") or "")
        text = params.get("text") or ""
        if not text.strip():
            raise ValueError("粘贴内容为空")
        return self._spawn_resolve_task(text)

    # ── 设置 ──

    def _get_settings(self, params: dict) -> dict:
        return self.config.to_dict()

    def _list_network_interfaces(self, params: dict) -> dict:
        """枚举可选网络接口（供设置页选择投屏/设备发现使用的网卡）"""
        return {
            "interfaces": list_network_interfaces(),
            "selected": self.config.network_interface,
        }

    def _save_settings(self, params: dict) -> None:
        settings = dict(params["settings"])

        # 部分更新：只处理真正传上来的字段。前端切协议时只发 {protocol}，
        # 这里读不到 friendly_name 必须保持原值——按旧逻辑（new_name=="" 才拦截）
        # 会把设备名写成 None，之后 description.xml 的 replace 抛 TypeError 返回 500。
        if "friendly_name" in settings:
            new_name = str(settings.get("friendly_name") or "").strip()
            if not new_name:
                # 空名不入库，但其余字段照常保存
                settings.pop("friendly_name")
            elif new_name != self.config.get_friendly_name():
                self.dlna_server.friendly_name = new_name
                DLNAHandler.friendly_name = new_name
                self.config.friendly_name = new_name
                logger.info(f"设备名称已更新: {new_name}")

        old_iface = self.config.network_interface
        self.config.update(settings)
        if "protocol" in settings:
            protocol = settings.get("protocol")
            if protocol:
                requested = self.config.set_protocol(str(protocol))
                if requested != self.protocol_mode:
                    self._switch_protocol(requested)
            else:
                # 非法/空值不留在配置里，避免 config.get_protocol() 与 protocol_mode 分裂；
                # 没传 protocol 的调用（例如只改设备名）不能动已保存的值
                self.config.settings.pop("protocol", None)
        self.config.save()

        # 网络接口变更：SSDP 需要重新绑定网卡（后台线程执行，避免阻塞
        # 命令响应——restart 含线程 join 与监听重建，约 1-2 秒）
        new_iface = self.config.network_interface
        if new_iface != old_iface:
            self.ssdp.preferred_ip = new_iface or None
            # 媒体服务器 LAN 链接同步切到选定网卡
            self.media_server._lan_ip = (
                new_iface or MediaServer._get_local_ip())
            threading.Thread(
                target=self._restart_ssdp, name="SSDP_RESTART",
                daemon=True).start()

    def _get_params(self, params: dict) -> dict:
        """后台可调参数：登记表 + 当前值（设置页据此渲染，改参数不用重新编译）"""
        return {"specs": app_params.specs()}

    def _save_params(self, params: dict) -> dict:
        values = params.get("values") or {}
        errors = app_params.apply(values)
        # 只落盘与默认值不同的覆盖项：将来版本改默认值时用户能跟着走
        self.config.settings[app_params.ADVANCED_KEY] = app_params.snapshot()
        self.config.save()
        logger.info(f"后台参数保存: {app_params.snapshot()}，未通过校验: {errors}")
        return {"ok": not errors, "errors": errors,
                "specs": app_params.specs()}

    def _restart_ssdp(self):
        try:
            self.ssdp.restart()
            logger.info(
                f"SSDP 已按选定接口重启: {self.config.network_interface or '自动'}")
        except Exception as e:
            logger.error(f"SSDP 重启失败: {e}")

    def _browser_result(self, params: dict) -> dict:
        """浏览器通道的渲染结果回传（Rust → sidecar，唤醒正在等的那条解析线程）

        这里不判成败也不记台账：等待方自己按 ok/error 决定这条规则让不让路，
        命令循环只做一次投递，绝不能被渲染内容拖住。
        """
        return browser_channel.deliver(params or {})

    # ── 投屏协议热重载 ──

    def _device_name_for(self, protocol: str) -> str:
        if protocol == PROTOCOL_NVA:
            return self.config.get_nva_name()
        return self.config.get_friendly_name() or 'HanCast'

    def _switch_protocol(self, protocol: str) -> None:
        """切换投屏协议并热重载，不重启进程。

        设备身份只换内容：UDN、端口、/description.xml 路径都不变，所以对端看到的
        仍是同一台设备，只是描述与 SSDP 条目按新协议重建。
        """
        previous = self.protocol_mode
        logger.info(f"投屏协议切换: {previous} -> {protocol}")

        # 先停掉接收端正在播的内容：切协议后旧会话/旧订阅都不再有效，
        # 不只看 NVA 会话——DLNA 投屏也要停，否则远端会挂在一个已改身份的端点上
        if self.protocol.get_state_transport_state() in ('PLAYING', 'PAUSED_PLAYBACK'):
            self.renderer.set_media_stop()
        self.nva_service.stop()

        self.protocol.set_state_url('')
        self.protocol_mode = protocol
        device_name = self._device_name_for(protocol)

        # 描述由 handler 动态读 config，这里只需换 SSDP 条目与 NVA 入口
        self.ssdp.set_protocol(protocol)
        self.ssdp.reload()
        self.ssdp._friendly_name = device_name
        self.dlna_server.friendly_name = device_name
        DLNAHandler.friendly_name = device_name

        if protocol == PROTOCOL_NVA:
            self.dlna_server.set_nva_service(self.nva_service)
            self.nva_service.start()
        else:
            self.dlna_server.set_nva_service(None)

        self._emit_event("protocol_changed", {"protocol": protocol})
        logger.info(f"投屏协议已生效: {protocol}")

    # ── 更新检查 ──

    @staticmethod
    def _parse_version(v: str) -> tuple:
        """将版本号字符串解析为可比较的元组，忽略末尾连续的 .0（2.1.6 == 2.1.6.0）"""
        import re
        nums = [int(n) for n in re.findall(r'\d+', v)]
        while len(nums) > 1 and nums[-1] == 0:
            nums.pop()
        return tuple(nums) if nums else (0,)

    def _check_update(self, params: dict) -> dict:
        """
        检查是否有新版本（实现下沉到 `update/manager.py`，这里只做参数与配置的搬运）。

        params:
            current_version: str  当前版本号 (来自 tauri.conf.json)
            sources: list[str]    **已忽略**，见下方注释；保留入参只为兼容旧壳层
            force: bool           是否忽略用户设置的"此版本不提示"
        返回:
            { has_update, current, latest, url, body, source, assets, selected, ... }
        """
        current_version = params.get("current_version", "0.0.0")
        force = bool(params.get("force", False))
        from .update import manager as app_update
        return app_update.check_for_update(
            current_version,
            ignored_version=str(self.config.ignored_update_version or ""),
            force=force,
        )

    def _ignore_update_version(self, params: dict) -> bool:
        """用户选择'此版本不再提示'，记录到配置"""
        version = params.get("version", "")
        if not version:
            return False
        self.config.ignore_update_version(version)
        return True

    # ── 设备投屏确认 (Device Guard) ──

    def _on_guard_confirm_request(self, pending) -> None:
        """Guard 确认请求回调 → 推送事件到前端"""
        event_data = {
            "request_id": pending.request_id,
            "device": pending.device_info,
            "timeout": self.device_guard.confirm_timeout,
        }
        protocol_io.emit_event("cast_confirm_request", event_data)

    def _respond_cast_confirm(self, params: dict) -> bool:
        """用户响应投屏确认"""
        request_id = params["request_id"]
        approved = params["approved"]
        policy = params.get("policy", "once")  # "once" | "always" | "blacklist"
        return self.device_guard.confirm(request_id, approved, policy)

    def _get_guard_devices(self, params: dict) -> dict:
        """获取设备确认列表"""
        return {
            "trusted": self.device_guard.get_trusted_devices(),
            "blacklisted": self.device_guard.get_blacklisted_devices(),
        }

    def _remove_guard_device(self, params: dict) -> bool:
        """移除设备（从信任/黑名单中删除）"""
        device_key = params["device_key"]
        return self.device_guard.remove_device(device_key)

    def _set_guard_policy(self, params: dict) -> bool:
        """修改设备策略"""
        device_key = params["device_key"]
        policy = params["policy"]  # "trusted" | "blacklisted"
        return self.device_guard.set_policy(device_key, policy)

    def _get_guard_settings(self, params: dict) -> dict:
        """获取设备确认设置"""
        return {
            "enabled": self.device_guard.enabled,
            "confirm_timeout": self.device_guard.confirm_timeout,
        }

    def _save_guard_settings(self, params: dict) -> None:
        """保存设备确认设置"""
        if "enabled" in params:
            self.device_guard.enabled = params["enabled"]
        if "confirm_timeout" in params:
            self.device_guard.confirm_timeout = params["confirm_timeout"]

    # ── MPV 管理 ──

    def _check_mpv(self, params: dict) -> dict:
        """检查 MPV 可用状态"""
        info = self.mpv_manager.check()
        return info.to_dict()

    def _set_mpv_path(self, params: dict) -> dict:
        """手动指定 MPV 路径"""
        path = params["path"]
        info = self.mpv_manager.set_path(path)

        # 设置成功后重新加载渲染器
        # 注意：新 renderer 必须完整接入 Protocol（回调 + 反向引用）并启动，
        # 否则旧 renderer 停掉后投屏就完全失效。
        if info.status.value == "ready" and info.path:
            logger.info(f"Reloading MPV renderer with path: {info.path}")
            old_renderer = self.renderer
            new_renderer = MPVRenderer(path=info.path)
            # 1. 让 Protocol 指向新 renderer（内部会把 protocol 注入新 renderer）
            self.protocol.set_renderer(new_renderer)
            # 2. 启动新 renderer（启动 MPV 进程 + IPC 线程）
            new_renderer.start()
            self.renderer = new_renderer
            # 电视端会话通过服务引用渲染器，换了实例必须同步
            self.nva_service.renderer = self.renderer
            # 3. 停掉旧 renderer（幂等：未启动时静默返回）
            try:
                old_renderer.shutdown()
            except Exception as e:
                logger.warning(f"Failed to shutdown old renderer: {e}")
            logger.info("MPV renderer reloaded successfully")

        return info.to_dict()

    # ── 屏幕投屏（电脑投屏到电视 / 浏览器）──

    def _list_screen_sources(self, params: dict) -> dict:
        """枚举屏幕/窗口/音频设备 + ffmpeg 状态"""
        return self.screencast.list_sources()

    def _start_screen_cast(self, params: dict) -> dict:
        """开始屏幕投屏（target: dlna / browser）"""
        return self.screencast.start(params)

    def _stop_screen_cast(self, params: dict) -> dict:
        """停止屏幕投屏"""
        return self.screencast.stop()

    def _screen_cast_status(self, params: dict) -> dict:
        """屏幕投屏状态"""
        return self.screencast.status()

    def _set_ffmpeg_path(self, params: dict) -> dict:
        """手动指定 FFmpeg 路径"""
        return self.screencast.set_ffmpeg_path(params)

    def _ffmpeg_status(self, params: dict) -> dict:
        """FFmpeg/FFprobe 检测报告：弹窗据此决定缺什么、给哪条安装命令

        refresh=true 时重新扫一遍（用户自己装完点「重新检测」就走这条）。
        """
        refresh = bool(params.get("refresh"))
        return self.screencast.ffmpeg.check(refresh=refresh)

    def _ffmpeg_download_start(self, params: dict) -> dict:
        """让程序自己把 FFmpeg 下到本程序目录（几百 MB，必须走后台任务）"""
        from .utils import ffmpeg_deps
        return ffmpeg_deps.start_download()

    def _update_release_info(self, params: dict) -> dict:
        """某版本的产物清单（`version` 为空 = 语义最新的已发布版）

        与 `check_update` 分开是有意为之：界面上「换一种安装包」（Linux 的 deb /
        rpm / AppImage / Arch 四选一）要在**不重新判版本**的前提下拿到清单。
        """
        from .update import manager as app_update
        return app_update.get_release(str(params.get("version") or ""))

    def _update_download_start(self, params: dict) -> dict:
        """起一次安装包下载（立即返回，进度靠 `update_download_status` 轮询）"""
        from .update import manager as app_update
        return app_update.start_download(
            str(params.get("asset") or ""), str(params.get("version") or ""))

    def _update_download_status(self, params: dict) -> dict:
        from .update import manager as app_update
        return app_update.download_status()

    def _update_download_cancel(self, params: dict) -> dict:
        from .update import manager as app_update
        return app_update.cancel_download()

    def _update_install_plan(self, params: dict) -> dict:
        """已下好的产物该怎么装（`kind` 决定壳层动作，见 update/manager.install_plan）"""
        from .update import manager as app_update
        return app_update.install_plan()

    def _ffmpeg_download_status(self, params: dict) -> dict:
        from .utils import ffmpeg_deps
        return ffmpeg_deps.download_status()

    # ── 手机镜像接收（Android → 本机）──

    def _mirror_status(self, params: dict) -> dict:
        """工具链 + 会话状态（refresh=true 时重新探测 adb / scrcpy）"""
        return self.mirror.status(refresh=bool(params.get("refresh")))

    def _mirror_devices(self, params: dict) -> dict:
        """`adb devices -l` 的解析结果（USB 与无线调试设备都在里面）"""
        return self.mirror.devices()

    def _mirror_connect(self, params: dict) -> dict:
        """adb connect <IP:端口>（已配对过的无线调试）"""
        return self.mirror.connect(params)

    def _mirror_start(self, params: dict) -> dict:
        """启动镜像会话（scrcpy 独立窗口）"""
        return self.mirror.start(params)

    def _mirror_stop(self, params: dict) -> dict:
        """停止镜像会话"""
        return self.mirror.stop()

    def _mirror_set_tool_path(self, params: dict) -> dict:
        """手动指定 adb / scrcpy 路径（空值＝恢复自动检测）"""
        return self.mirror.set_tool_path(params)

    # ── 日志查看（排错）──

    def _get_logs(self, params: dict) -> dict:
        """读取日志尾部并按模块/级别/关键字过滤"""
        from .utils import logger as log_mod
        return log_mod.read_logs(
            limit=int(params.get("limit") or 400),
            module=params.get("module") or None,
            level=params.get("level") or None,
            keyword=params.get("keyword") or None,
            include_older=bool(params.get("include_older")),
        )

    def _set_log_level(self, params: dict) -> dict:
        """运行时调整日志级别（排错时打开 DEBUG）"""
        from .utils import logger as log_mod
        level = log_mod.set_level(params.get("level", "INFO"))
        return {"ok": True, "level": level}

    def _frontend_log(self, params: dict) -> dict:
        """把前端（WebView）里的报错写进同一份 hancast.log。

        为什么需要它：界面上有一块区域整个不见、或者按钮点了没反应，这类问题发生在
        WebView 里，Python 侧一无所知——2026-11-03 用户报「首页中间的媒体输入区自己
        消失了」，翻遍日志只有 DLNA 的 SOAP 记录，查不到任何线索。前端现在把
        error/unhandledrejection/组件错误都通过这里落盘，后台日志面板能直接看到。
        """
        level = str(params.get("level") or "error").lower()
        message = str(params.get("message") or "")[:2000]
        stack = str(params.get("stack") or "")[:4000]
        source = str(params.get("source") or "webview")
        text = f"[webview/{source}] {message}" + (f"\n{stack}" if stack else "")
        if level == "warn":
            logger.warning(text)
        elif level == "info":
            logger.info(text)
        else:
            logger.error(text)
        return {"ok": True}
