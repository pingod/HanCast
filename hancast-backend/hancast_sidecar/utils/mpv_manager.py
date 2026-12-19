"""
MPV 管理器 — 检测 / 路径管理

MPV 已内置打包到程序目录 mpv/，本模块负责检测和路径配置。
"""

import os
import sys
import logging
import subprocess
from typing import Optional

from ..models.mpv import MpvStatus, MpvInfo
from .config import Config

logger = logging.getLogger("hancast.mpv_manager")


class MpvManager:
    """MPV 检测、路径管理"""

    def __init__(self, config: Config):
        self.config = config
        self.base_path = self._get_base_path()
        self.mpv_dir = os.path.join(self.base_path, "mpv")

    # ────────────────────────────────────────
    # 公开接口
    # ────────────────────────────────────────

    def check(self) -> MpvInfo:
        """检查 MPV 是否可用"""
        logger.info(f"[MPV Manager] Checking MPV, base_path: {self.base_path}, mpv_dir: {self.mpv_dir}")

        # 1. 用户手动指定的路径
        # 只信任 manual 来源：随包的 mpv 固定在 base_path/mpv 下，每次现算。
        # 若把它按绝对路径落盘，换安装目录或换机后就会指向旧目录（开发机残留）。
        mpv_cfg = self.config.get_mpv()
        if mpv_cfg.get("source") == "manual" and mpv_cfg.get("path"):
            if self._validate_mpv(mpv_cfg["path"]):
                logger.info(f"[MPV Manager] Found configured MPV: {mpv_cfg['path']}")
                return MpvInfo(
                    status=MpvStatus.READY,
                    path=mpv_cfg["path"],
                    version=mpv_cfg.get("version"),
                    source=mpv_cfg.get("source", "manual"),
                )
            logger.warning(f"Configured MPV path no longer valid: {mpv_cfg['path']}")

        # 2. 程序目录 mpv/
        # 随包 mpv 是 CI 的 Ubuntu runner 上那份构建，Arch/CachyOS 这类滚动发行版的
        # ffmpeg soname 对不上（实测 /usr/lib/HanCast/mpv/mpv 的 ldd 报
        # libavcodec.so.60 => not found 等 10 条），文件在但跑不起来。
        # 以前这一层不验就直接 READY 并写进配置，于是系统里装了能用的 mpv
        # 也永远走不到第 3 步——接收端播放全废，而且日志只说 MPV status 是就绪的。
        local = self._find_in_program_dir()
        if local:
            if self._validate_mpv(local):
                logger.info(f"[MPV Manager] Found bundled MPV: {local}")
                # 不落盘：路径随程序目录变化，现算比持久化更可靠
                return MpvInfo(status=MpvStatus.READY, path=local, source="bundled")
            logger.warning(
                f"[MPV Manager] Bundled MPV exists but cannot run, fall back to system: {local}"
            )

        # 3. 系统 PATH
        system = self._find_in_path()
        if system:
            logger.info(f"[MPV Manager] Found system MPV: {system}")
            return MpvInfo(status=MpvStatus.READY, path=system, source="system")

        logger.warning(f"[MPV Manager] MPV not found! mpv_dir exists: {os.path.isdir(self.mpv_dir)}")
        if os.path.isdir(self.mpv_dir):
            logger.info(f"[MPV Manager] Contents of mpv_dir: {os.listdir(self.mpv_dir)}")
        return MpvInfo(status=MpvStatus.NOT_FOUND)

    def set_path(self, path: str) -> MpvInfo:
        """手动指定 MPV 路径"""
        path = os.path.abspath(path)

        if not os.path.isfile(path):
            return MpvInfo(
                status=MpvStatus.ERROR,
                error=f"文件不存在: {path}",
            )

        if not self._validate_mpv(path):
            return MpvInfo(
                status=MpvStatus.ERROR,
                error="不是有效的 MPV 可执行文件",
            )

        info = MpvInfo(
            status=MpvStatus.READY,
            path=path,
            source="manual",
        )
        self._save_to_config(info)
        return info

    # ────────────────────────────────────────
    # 内部方法
    # ────────────────────────────────────────

    def _get_base_path(self) -> str:
        """获取程序根目录（项目根，含 mpv/ 子目录的层级）

        Tauri 打包后目录结构:
            {install_dir}/
            ├── hancast-sidecar.exe
            ├── HanCast.exe
            ├── mpv/mpv.exe
            ├── hancast_sidecar/
            └── *.dll, *.pyd

        开发环境:
            项目根/
            ├── mpv/mpv.exe
            └── hancast-backend/hancast_sidecar/utils/mpv_manager.py

        macOS 打包版是 ``HanCast.app/Contents/Resources/mpv/mpv.app``
        （Rust 把 current_dir 设成 resource_dir），Windows/Linux 是 ``mpv/mpv.exe``
        或 ``mpv/mpv``。以前这里只探 ``mpv/mpv.exe``，于是 macOS 上永远命中不了，
        退到「向上 4 级」算出的 ``Contents/``，随包的 mpv 就在隔壁 Resources 里
        却看不见 —— 装了 Homebrew mpv 的机器被 PATH 兜住，干净的机器直接没播放器。
        """
        # 尝试多个可能的路径
        candidates = [
            os.getcwd(),  # Rust 设置的 current_dir
            os.path.dirname(sys.executable),  # sidecar exe 所在目录
        ]

        for path in candidates:
            if self._has_bundled_mpv(path):
                logger.info(f"[MPV Manager] Found mpv at: {path}")
                return path

        # 开发环境：向上 4 级
        dev_path = os.path.dirname(
            os.path.dirname(
                os.path.dirname(
                    os.path.dirname(os.path.abspath(__file__))
                )
            )
        )
        logger.info(f"[MPV Manager] Using dev_path: {dev_path}")
        return dev_path

    def _has_bundled_mpv(self, base: str) -> bool:
        """这一层目录下是否带着 mpv（含 macOS 的 mpv.app 这种 bundle 形态）"""
        d = os.path.join(base, "mpv")
        names = ("mpv.exe", "mpv") if os.name == "nt" else ("mpv",)
        if any(os.path.isfile(os.path.join(d, n)) for n in names):
            return True
        return os.path.isdir(os.path.join(d, "mpv.app"))

    def _find_in_program_dir(self) -> Optional[str]:
        """在程序目录 mpv/ 中查找 mpv 可执行文件"""
        if os.name == "nt":
            candidates = [
                os.path.join(self.mpv_dir, "mpv.exe"),
                os.path.join(self.mpv_dir, "mpv-x86_64", "mpv.exe"),
            ]
        else:
            candidates = [
                os.path.join(self.mpv_dir, "mpv"),
                os.path.join(self.mpv_dir, "mpv-x86_64", "mpv"),
            ]

        for p in candidates:
            if os.path.isfile(p):
                return p

        # 递归查找
        if os.path.isdir(self.mpv_dir):
            for root, _, files in os.walk(self.mpv_dir):
                for name in files:
                    if name.lower() in ("mpv.exe", "mpv"):
                        return os.path.join(root, name)

        return None

    def _find_in_path(self) -> Optional[str]:
        """检查系统 PATH 中是否有 mpv"""
        mpv_name = "mpv.exe" if os.name == "nt" else "mpv"
        for dir_path in os.environ.get("PATH", "").split(os.pathsep):
            candidate = os.path.join(dir_path, mpv_name)
            if os.path.isfile(candidate):
                return candidate
        return None

    def _validate_mpv(self, path: str) -> bool:
        """验证 mpv 是否可执行"""
        try:
            result = subprocess.run(
                [path, "--version"],
                capture_output=True,
                text=True,
                # mpv 输出按 UTF-8 写；Windows 上默认按 cp936 解码，
                # 用户名/路径含中文时解码异常会让校验直接失败
                encoding="utf-8", errors="replace",
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
            return result.returncode == 0
        except (OSError, subprocess.TimeoutExpired):
            return False

    def _save_to_config(self, info: MpvInfo):
        """保存 MPV 信息到配置"""
        self.config.set_mpv({
            "path": info.path,
            "source": info.source,
            "version": info.version,
        })
