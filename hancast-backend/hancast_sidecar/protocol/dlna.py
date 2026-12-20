"""
DLNA 协议

改动点:
- 移除 CherryPy 依赖
- 提取为独立类
- 添加异步支持
- 集成 aiohttp 服务
"""

import time
import uuid
import http.client
import logging
import threading
import requests
from lxml import etree
from queue import Queue
from typing import Optional, Dict, List, Callable
from urllib.parse import urlparse
from ..models.device import Device, find_avtransport_control_url
from ..utils.platform_info import build_server_info
from ..media import cast_failures

logger = logging.getLogger("hancast.dlna")

# 设备描述、SCPD、SOAP 控制都是链路内 HTTP：必须绕过系统代理。
# macOS 的代理例外列表写成 CIDR（192.168.0.0/16）时 urllib 认不出来，
# requests 会把发往电视/电脑的请求送进 127.0.0.1:7890 这类本地代理，
# 代理一掉线就是「电视黑屏/设备发现不了」，日志里只剩一句超时。
_NO_PROXY = {"http": "", "https": ""}

# 控制端传进来的参数一律是字符串，且各家写法不统一（Mute 见过 '1'/'true'/'yes'）
_TRUE_TOKENS = {'1', 'true', 'yes', 'on'}
_FALSE_TOKENS = {'0', 'false', 'no', 'off', ''}

# 出站动作 → 失败台账的阶段名（media/cast_failures.py 的 STAGES）
_ACTION_STAGE = {
    "SetAVTransportURI": "set_uri",
    "Play": "play",
    "Stop": "stop",
}

# ── 入站 SOAP 信封的容错 ──
# 见 docs/故障排查.md §5.4：部分控制点（2026-10-25 现场抓到一例）会把
# `<?xml version="1.0"?>` 前面垫一堆空格再发过来。XML 规范确实规定声明必须在
# 文档最开头，libxml 也就严格地报 `XML declaration allowed only at the start of
# the document`——但**前导空白与 BOM 不影响根元素解析**，为了它把整次投屏判成
# HTTP 500（控制端只看到「投不上」）是我们自己的事：动作分发根本没走到，
# Device Guard 的确认弹窗也就永远不会出现。
# 所以这里只剔除**字节级前导垃圾**（空白 + UTF-8 BOM），正文一字节不动。
_LEADING_JUNK = b" \t\r\n\x0b\x0c"
_UTF8_BOM = b"\xef\xbb\xbf"


def strip_soap_leading_junk(raw):
    """剔除 SOAP 请求体的前导空白 / UTF-8 BOM，返回 (干净字节, 被剔掉的字节数)

    开头的清理做成循环：`BOM → 空白 → BOM` 交替出现也能清干净（各家写法不一）。
    只动开头，正文一字节不改。
    """
    if isinstance(raw, str):
        original = raw.encode('utf-8', 'replace')
    elif isinstance(raw, (bytes, bytearray)):
        original = bytes(raw)
    else:
        original = b''
    body = original
    while True:
        cleaned = body.lstrip(_LEADING_JUNK)
        if cleaned.startswith(_UTF8_BOM):
            cleaned = cleaned[len(_UTF8_BOM):]
        if cleaned == body:
            break
        body = cleaned
    return body, len(original) - len(body)


class SoapFault(Exception):
    """按 UPnP 规范回 SOAP Fault，而不是让异常冒泡成 HTTP 500"""

    def __init__(self, error_code: int, error_description: str):
        super().__init__(f"{error_code}: {error_description}")
        self.error_code = error_code
        self.error_description = error_description

# 应用版本，由 CommandHandler 构造 DLNAProtocol 时注入（见 set_app_version）。
# 默认值仅用于单元测试直接实例化本模块的场景。
_APP_VERSION = "0.0.0"


def set_app_version(version: str) -> None:
    """注入应用版本号，供 UPnP SERVER 头使用"""
    global _APP_VERSION
    _APP_VERSION = version


def build_didl_item(uri: str, mime_type: str, title: str = "HanCast") -> str:
    """构造 SetAVTransportURI 的 DIDL-Lite 元数据。

    渲染器靠 res 的 protocolInfo 决定用哪套解码栈：直播 HLS 必须显式标成
    application/vnd.apple.mpegurl，否则部分电视（尤其只走 URL 后缀猜类型的
    型号）把它当普通文件下载，结果是收了命令却一次都不来拉流。
    """
    from xml.sax.saxutils import escape, quoteattr
    return (
        '<DIDL-Lite xmlns="urn:schemas-upnp-org:metadata-1-0/DIDL-Lite/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" '
        'xmlns:upnp="urn:schemas-upnp-org:metadata-1-0/upnp/">'
        '<item id="0" parentID="-1" restricted="1">'
        f'<dc:title>{escape(title or "HanCast")}</dc:title>'
        '<upnp:class>object.item.videoItem</upnp:class>'
        f'<res protocolInfo={quoteattr("http-get:*:" + mime_type + ":*")}>'
        f'{escape(uri)}</res>'
        '</item></DIDL-Lite>'
    )


class ControlUrlUnavailable(Exception):
    """解析不出设备的 AVTransport 控制地址：SOAP 无处可发，电视根本没收过命令"""


class RendererUnresponsive(Exception):
    """设备控制服务返回 5xx：电视端的 DLNA 服务已退出或崩溃"""


NS_AVTRANSPORT = "urn:schemas-upnp-org:service:AVTransport:1"
NS_RENDERING = "urn:schemas-upnp-org:service:RenderingControl:1"
NS_CONNECTION = "urn:schemas-upnp-org:service:ConnectionManager:1"

SERVICE_STATE_OBSERVED = {
    "AVTransport": ['TransportState',
                    'TransportStatus',
                    'CurrentMediaDuration',
                    'CurrentTrackDuration',
                    'CurrentTrack',
                    'NumberOfTracks'],
    "RenderingControl": ['Volume', 'Mute'],
    "ConnectionManager": ['A_ARG_TYPE_Direction',
                          'SinkProtocolInfo',
                          'CurrentConnectionIDs']
}


class ObserveClient:
    def __init__(self, service, url, timeout=1800):
        self.url = url
        self.service = service
        self.startTime = int(time.time())
        self.sid = f"uuid:{uuid.uuid4()}"
        self.timeout = timeout
        self.seq = 0
        # 用 urlparse 而不是 `//([0-9:.]*)`：那个正则只认数字/点/冒号，控制点
        # 报 `http://phone.local:1234/cb` 这类主机名时 host 会解析成空串
        # （之后每条 NOTIFY 都连不上），没有 `//` 的 CALLBACK 更会让
        # `findall(...)[0]` 直接 IndexError，把 do_SUBSCRIBE 打断成掉连接。
        parsed = urlparse(url or "")
        self.scheme = parsed.scheme or "http"
        self.host = parsed.netloc
        self.path = (parsed.path or "/") + (f"?{parsed.query}" if parsed.query else "")
        self.error = 0

    def is_timeout(self):
        return int(time.time()) - self.startTime > self.timeout

    def update(self, timeout=1800):
        self.startTime = int(time.time())
        self.timeout = timeout

    def send_event_callback(self, data):
        """Sending event data to client"""
        if not self.host:
            # 解析不出主机就不要再逐条尝试：空主机名只会抛连接异常
            logger.warning(f"EVENT SKIP: 订阅地址没有主机名 url={self.url!r}")
            return
        logger.info(f"EVENT NOTIFY: service={self.service} to={self.host} "
                    f"seq={self.seq} data={list(data.keys())}")
        headers = {"NT": "upnp:event",
                   "NTS": "upnp:propchange",
                   "CONTENT-TYPE": 'text/xml; charset="utf-8"',
                   "SERVER": build_server_info(_APP_VERSION),
                   "SID": self.sid,
                   "SEQ": self.seq,
                   "TIMEOUT": f"Second-{self.timeout}"
                   }
        namespace = 'urn:schemas-upnp-org:event-1-0'
        root = etree.Element(etree.QName(namespace, 'propertyset'),
                             nsmap={'e': namespace})
        if self.service == 'ConnectionManager':
            for i in data:
                prop = etree.SubElement(
                    root, '{urn:schemas-upnp-org:event-1-0}property')
                item = etree.SubElement(prop, i)
                item.text = str(data[i])
        else:
            prop = etree.SubElement(
                root, '{urn:schemas-upnp-org:event-1-0}property')
            last_change = etree.SubElement(prop, 'LastChange')
            event = etree.Element('Event')
            event.attrib['xmlns'] = 'urn:schemas-upnp-org:metadata-1-0/AVT/'
            instance_id = etree.SubElement(event, 'InstanceID')
            instance_id.set('val', '0')
            for i in data:
                p = etree.SubElement(instance_id, i)
                p.set('val', str(data[i]))
            last_change.text = etree.tostring(event, encoding="UTF-8").decode()
        data = etree.tostring(root, encoding="UTF-8")
        logger.debug("Prop Change---------")
        logger.debug(data)
        conn = http.client.HTTPConnection(self.host, timeout=5)
        conn.request("NOTIFY", self.path, data, headers)
        conn.close()
        self.seq = self.seq + 1


class Service:
    service_map = {}

    @classmethod
    def get(cls, name):
        return cls.service_map.get(name, Service(name))

    @classmethod
    def build(cls, name, ns, actions):
        cls.service_map[name] = Service(name, ns, actions)

    def __init__(self, name, namespace='', actions={}):
        self.name = name
        self.namespace = namespace
        self.actions = actions


class DLNAProtocol:
    """DLNA 协议实现"""

    def __init__(self):
        self._device: Optional[Device] = None
        self._control_url: Optional[str] = None
        self._last_resolve_attempt: float = 0.0
        self._renderer = None  # 渲染器引用，由 set_renderer() 设置
        self.running = False
        self.state_list = {}
        self.action_list = {}
        self.event_thread = None
        self.event_subscribes = {}  # subscribe devices
        self.state_queue = Queue()  # states needed be send to subscribe devices
        self.removed_device_queue = Queue()  # devices needed be removed
        self.append_device_queue = Queue()  # devices needed be added

        # 回调函数 (必须在 init_state 之前初始化)
        self._on_state_change: Optional[Callable[[str, any], None]] = None
        # 附加状态监听器（如 NVA 广播）：与主回调并存，互不覆盖
        self._state_listeners: List[Callable[[str, any], None]] = []

        # 设备确认 (Device Guard)
        self._device_guard = None
        self._caller_ip: Optional[str] = None

        # 记录 SetAVTransportURI 的时间戳与来源，用于：
        # 1. 忽略投屏控制器在播放初期发送的冗余 Seek(0)
        # 2. 忽略 SetAVTransportURI 后紧跟着到达的 Stop（控制点清理旧会话的竞态）
        self._last_set_uri_time: float = 0
        self._last_set_uri_caller: Optional[str] = None

        self.init_services()  # create services handle function from xml file
        self.init_state()  # set default value

    def set_callbacks(
        self,
        on_state_change: Optional[Callable[[str, any], None]] = None
    ):
        """设置回调函数"""
        self._on_state_change = on_state_change

    def set_renderer(self, renderer):
        """设置渲染器引用

        SOAP 处理方法需要通过此引用调用 MPV 播放器。
        新版改为直接引用。
        """
        self._renderer = renderer
        # 将 protocol 自身设置到 renderer，使 renderer 状态变化能回调到 protocol
        if renderer:
            renderer.set_protocol(self)

    def set_device_guard(self, guard):
        """设置设备确认管理器"""
        self._device_guard = guard

    def set_on_state_change(self, callback):
        """设置状态变化回调函数（主回调，兼容旧调用）"""
        self._on_state_change = callback

    def add_state_listener(self, listener):
        """追加状态监听器

        主回调只有一个（前端事件占用），其他消费者用监听器列表追加，
        互不覆盖：NVA 需要把同样的状态翻译成电视端广播。
        """
        if listener not in self._state_listeners:
            self._state_listeners.append(listener)

    def remove_state_listener(self, listener):
        if listener in self._state_listeners:
            self._state_listeners.remove(listener)

    def init_state(self):
        """初始化状态"""
        self.set_state('CurrentPlayMode', 'NORMAL')
        self.set_state('TransportPlaySpeed', 1)
        self.set_state('TransportStatus', 'OK')
        self.set_state('RelativeCounterPosition', 2147483647)
        self.set_state('AbsoluteCounterPosition', 2147483647)
        self.set_state('A_ARG_TYPE_Direction', 'Output')
        self.set_state('CurrentConnectionIDs', '0')
        # 控制点会拿 SCPD 的 allowedValueList 校验这些值，'None' 不在表里（应为 'NONE'）
        self.set_state('PlaybackStorageMedium', 'NONE')
        self.set_state('PossiblePlaybackStorageMedia', 'NETWORK')
        self.set_state('CurrentMediaDuration', '00:00:00')
        self.set_state('CurrentTrackDuration', '00:00:00')
        self.set_state('RelativeTimePosition', '00:00:00')
        self.set_state('AbsoluteTimePosition', '00:00:00')
        # 加载 SinkProtocolInfo — 告诉 DLNA 控制器支持哪些媒体格式
        # 缺失此初始化会导致 GetProtocolInfo 返回空列表，控制器可能拒绝设备
        self._load_sink_protocol_info()

    def _load_sink_protocol_info(self):
        """加载 SinkProtocolInfo — 媒体格式支持列表

        从 SinkProtocolInfo.csv 读取支持的媒体格式，设置到状态变量中。
        DLNA 控制器通过 ConnectionManager.GetProtocolInfo 查询此列表，
        以确定设备支持哪些媒体格式。如果返回空列表，控制器可能认为
        设备不支持任何媒体而拒绝投屏。
        """
        import os
        csv_path = os.path.join(
            os.path.dirname(__file__), '..', 'xml', 'SinkProtocolInfo.csv')
        try:
            with open(csv_path, 'r', encoding='utf-8') as f:
                protocol_info = f.read().strip()
            self.set_state('SinkProtocolInfo', protocol_info)
            logger.info(f"Loaded SinkProtocolInfo: {len(protocol_info)} chars")
        except FileNotFoundError:
            # 回退：使用基本的媒体格式列表
            fallback = ','.join([
                'http-get:*:video/mp4:*',
                'http-get:*:video/x-matroska:*',
                'http-get:*:video/webm:*',
                'http-get:*:video/mpeg:*',
                'http-get:*:video/mpeg4:*',
                'http-get:*:video/avi:*',
                'http-get:*:video/x-flv:*',
                'http-get:*:video/quicktime:*',
                'http-get:*:audio/mpeg:*',
                'http-get:*:audio/mp4:*',
                'http-get:*:audio/x-flac:*',
                'http-get:*:audio/ogg:*',
                'http-get:*:audio/wav:*',
                'http-get:*:image/jpeg:*',
                'http-get:*:image/png:*',
                'http-get:*:image/gif:*',
            ])
            self.set_state('SinkProtocolInfo', fallback)
            logger.warning(f"SinkProtocolInfo.csv not found, using fallback: {csv_path}")

    def init_services(self, xml_dir: str = None):
        """初始化服务"""
        import os
        if xml_dir is None:
            xml_dir = os.path.join(os.path.dirname(__file__), '..', 'xml')

        description = os.path.join(xml_dir, 'Description.xml')
        if not os.path.exists(description):
            logger.warning(f"Description.xml not found at {description}")
            return

        desc = etree.parse(description).getroot()
        for service_type in desc.iter('{urn:schemas-upnp-org:device-1-0}serviceType'):
            namespace = service_type.text
            service = service_type.text.split(":")[3]
            xml_path = os.path.join(xml_dir, f'{service}.xml')
            if os.path.exists(xml_path):
                self.build_action(namespace, service, etree.parse(xml_path).getroot())

    def build_action(self, namespace, service, xml):
        """Build action and variable list from xml file"""
        ns = '{urn:schemas-upnp-org:service-1-0}'
        # get state variable from xml file
        for state_variable in xml.iter(ns + 'stateVariable'):
            name = state_variable.find(ns + "name").text

            data = StateVariable(name,
                                 state_variable.attrib['sendEvents'],
                                 state_variable.find(ns + "dataType").text,
                                 service)
            default_value = state_variable.find(ns + "defaultValue")
            if default_value is not None:
                data.set_value(default_value.text)
            allowed_value_list = state_variable.find(ns + "allowedValueList")
            if allowed_value_list is not None:
                values = [
                    value.text
                    for value in allowed_value_list.findall(ns + "allowedValue")
                ]
                data.set_allowed_value_list(values)

            allowed_value_range = state_variable.find(ns + "allowedValueRange")
            if allowed_value_range is not None:
                data.set_allowed_value_range(
                    int(allowed_value_range.find(ns + "minimum").text),
                    int(allowed_value_range.find(ns + "maximum").text))
            self.state_list[name] = data

        # get action from xml file
        actions = {}
        for action in xml.iter(ns + 'action'):
            name = action.find(ns + "name").text
            input = []
            output = []
            argument_list = action.find(ns + "argumentList")
            if argument_list is not None:
                for argument in argument_list.findall(ns + 'argument'):
                    data = Argument(
                        argument.find(ns + "name").text,
                        argument.find(ns + "relatedStateVariable").text)
                    if argument.find(ns + "direction").text == 'in':
                        input.append(data)
                    else:
                        output.append(data)
            actions[name] = Action(name, input, output)
        Service.build(service, namespace, actions)

    def set_device(self, device: Device):
        """设置目标设备（用于控制端模式）"""
        self._device = device
        self._resolve_control_url()

    def has_control_url(self) -> bool:
        """是否已解析到可用的控制地址"""
        return bool(self._control_url)

    def play(self, media_uri: str = None, metadata: str = ""):
        """播放媒体"""
        if media_uri and self._device:
            # 先停止远端现有播放，确保远端处于空闲状态
            try:
                self._send_action(
                    NS_AVTRANSPORT, "Stop",
                    {"InstanceID": 0}
                )
            except Exception:
                pass
            time.sleep(0.3)

            # 设置 URI
            if self._send_action(
                NS_AVTRANSPORT, "SetAVTransportURI",
                {
                    "InstanceID": 0,
                    "CurrentURI": media_uri,
                    "CurrentURIMetaData": metadata,
                }
            ) is None:
                raise ControlUrlUnavailable(
                    f"{self._device.display_name} 的播放控制接口不可达"
                    f"（没能解析出它的 AVTransport 地址）")
            self.set_state('CurrentTrackURI', media_uri)

            # 等待远端加载媒体（通过轮询 TrackDuration 判断）
            self._wait_for_media_ready(timeout=3.0)

        # 发送 Play
        if self._device:
            self._send_action(
                NS_AVTRANSPORT, "Play",
                {"InstanceID": 0, "Speed": 1}
            )
        self.set_state('TransportState', 'PLAYING')

    def _wait_for_media_ready(self, timeout: float = 5.0) -> bool:
        """等待远端设备媒体加载完成（通过轮询 TrackDuration 判断）"""
        if not self._device:
            return True
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                pos_info = self.get_position_info()
                duration = pos_info.get('TrackDuration', '00:00:00')
                if duration and duration != '00:00:00':
                    logger.debug(f"Remote media ready, duration: {duration}")
                    return True
            except Exception:
                pass
            time.sleep(0.3)
        name = getattr(self._device, 'display_name', '?')
        logger.warning(f"Media not ready on {name} within {timeout:.0f}s "
                       f"(TrackDuration 一直 00:00:00)，仍继续发送 Play")
        cast_failures.record(
            getattr(self._device, 'id', ''), name, "media_ready",
            f"等待 {timeout:.0f}s 内电视未开始缓冲（TrackDuration 仍为 00:00:00）")
        return False

    def stop(self) -> bool:
        """停止播放，返回 Stop 动作是否真的送达远端。

        控制地址解析不出来时 `_send_action` 只记 warning 并返回 None——若不把
        这个结果带出去，调用方会把「一条指令都没发出去」当成「已停止」，
        用户看到 UI 关了、电视却还在播，这正是「投屏停不下来」的形态。
        """
        delivered = True
        if self._device:
            delivered = self._send_action(
                NS_AVTRANSPORT, "Stop",
                {"InstanceID": 0}
            ) is not None
        self.set_state('TransportState', 'STOPPED')
        return delivered

    def pause(self):
        """暂停播放"""
        if self._device:
            self._send_action(
                NS_AVTRANSPORT, "Pause",
                {"InstanceID": 0}
            )
        self.set_state('TransportState', 'PAUSED_PLAYBACK')

    def seek(self, position: str):
        """跳转到指定位置 (HH:MM:SS)"""
        if self._device:
            self._send_action(
                NS_AVTRANSPORT, "Seek",
                {
                    "InstanceID": 0,
                    "Unit": "REL_TIME",
                    "Target": position,
                }
            )
        self.set_state('RelativeTimePosition', position)
        self.set_state('AbsoluteTimePosition', position)

    def set_volume(self, volume: int):
        """设置音量 (0-100)"""
        if self._device:
            self._send_action(
                NS_RENDERING, "SetVolume",
                {
                    "InstanceID": 0,
                    "Channel": "Master",
                    "DesiredVolume": volume,
                }
            )
        self.set_state('Volume', volume)

    def set_mute(self, muted: bool):
        """设置静音"""
        if self._device:
            self._send_action(
                NS_RENDERING, "SetMute",
                {
                    "InstanceID": 0,
                    "Channel": "Master",
                    "DesiredMute": 1 if muted else 0,
                }
            )
        self.set_state('Mute', muted)

    def add_subscribe(self, service, url, timeout=1800):
        """Add a DLNA client to subscribe list"""
        logger.info(f"SUBSCRIBE ADD: service={service} url={url} timeout={timeout}")
        for client in self.event_subscribes:
            if self.event_subscribes[client].url == url and \
                    self.event_subscribes[client].service == service:
                s = self.event_subscribes[client]
                s.update(timeout)
                logger.debug("SUBSCRIBE UPDATE")
                return {
                    "SID": s.sid,
                    "TIMEOUT": f"Second-{s.timeout}"
                }
        logger.debug("SUBSCRIBE ADD")
        client = ObserveClient(service, url, timeout)
        self.append_device_queue.put(client)
        threading.Thread(target=self.send_init_event,
                         kwargs={
                             'service': service,
                             'client': client
                         }).start()
        return {
            "SID": client.sid,
            "TIMEOUT": f"Second-{client.timeout}"
        }

    def send_init_event(self, service, client):
        """When there is a client subscription,
        the first event callback will send all the state values of the service."""
        data = {}
        for state in SERVICE_STATE_OBSERVED[service]:
            data[state] = self.state_list[state].value
        try:
            client.send_event_callback(data)
        except Exception as e:
            logger.error(str(e))

    def remove_subscribe(self, sid):
        """Remove a DLNA client from subscribe list"""
        if sid in self.event_subscribes:
            self.removed_device_queue.put(sid)
        return 200

    def renew_subscribe(self, sid, timeout=1800):
        """Renew a DLNA client in subscribe list"""
        if sid in self.event_subscribes:
            self.event_subscribes[sid].update(timeout)
            return 200
        return 412

    def send_states_to_clients(self, state_change_list):
        """Sending the states in the stateChangeList to the clients which subscribe to them."""
        if not bool(state_change_list):
            return
        logger.debug(f"EVENT: state_change={list(state_change_list.keys())}, "
                    f"subscribers={len(self.event_subscribes)}")
        # remove offline clients
        while not self.removed_device_queue.empty():
            sid = self.removed_device_queue.get()
            logger.info("Remove client: {}".format(sid))
            # 用 pop：同一个 SID 可能被排进队列两次（控制点连发两次 UNSUBSCRIBE，
            # 或超时移除与显式移除撞在一起）。早先这里是 `del`，第二次必然
            # KeyError，而异常会穿出 event() 的循环把 DLNA 事件线程**永久打死**
            # ——此后所有订阅者都收不到 LastChange NOTIFY，running 却还是 True。
            self.event_subscribes.pop(sid, None)
            self.removed_device_queue.task_done()
        # add clients
        while not self.append_device_queue.empty():
            client = self.append_device_queue.get()
            self.event_subscribes[client.sid] = client
            self.append_device_queue.task_done()
        # send stateChangeList to client
        for sid in self.event_subscribes:
            client = self.event_subscribes[sid]
            if client.is_timeout():
                self.remove_subscribe(client.sid)
                continue
            try:
                # Only send state which within the service
                state = {}
                for name in state_change_list:
                    if self.state_list[name].service == client.service:
                        state[name] = state_change_list[name]
                if len(state) == 0:
                    continue
                client.send_event_callback(state)

            except Exception as e:
                logger.error("send event error: " + str(e))
                client.error = client.error + 1
                if client.error > 10:
                    logger.debug("remove " + client.sid)
                    self.remove_subscribe(client.sid)

    def event(self):
        """DLNA Event thread
        If a DLNA client subscribes to the dlna event,
        it will automatically send the event to the client when the renderer state changes."""
        while self.running:
            if not self.state_queue.empty():
                state = {}
                while not self.state_queue.empty():
                    k, v = self.state_queue.get()
                    state[k] = v
                    self.state_queue.task_done()
                # 这一轮出任何异常都不能让它穿出 while —— 线程一死就再没人重启
                # （start() 见 running=True 直接返回），表现为「事件订阅静默失效」。
                try:
                    self.send_states_to_clients(state)
                except Exception:
                    logger.exception("DLNA 事件分发失败（线程继续运行）")
            time.sleep(1)

    def call(self, rawbody, caller_ip: str = None):
        """Processing requests from DLNA clients"""
        self._caller_ip = caller_ip
        # ── 入站信封容错（docs/故障排查.md §5.4）──
        # 先剔前导空白/BOM，再把解析失败收成 SOAP Fault。此前 `etree.fromstring`
        # 直接把 libxml 异常抛给 server.py 的 catch，用户侧只得到一次裸 HTTP 500
        # （控制点显示「投屏失败」，我们日志里连是哪个设备发的都没有）。
        body, junk_len = strip_soap_leading_junk(rawbody)
        if junk_len:
            logger.warning(
                f"SOAP body from {caller_ip} 带 {junk_len} 字节前导空白/BOM，"
                f"已剔除后继续处理（该控制点写法不合 XML 规范）")
        try:
            root = etree.fromstring(body)[0][0]
        except Exception as e:
            # UPnP 没有为「信封本身不合法」定义错误码。取最贴近的 402（参数无法
            # 解析），并把解析器原文带进 errorDescription——控制点至少读得到原因。
            logger.warning(
                f"Unparseable SOAP envelope from {caller_ip}: {e} "
                f"body={body[:200]!r}")
            return self._build_fault(402, f'Unparseable SOAP envelope: {e}')
        param = {}
        for node in root:
            # 提取本地名 (去掉命名空间前缀)，与 XML 定义的 argument name 匹配
            # 例如 {urn:...}InstanceID → InstanceID
            local_name = etree.QName(node.tag).localname
            param[local_name] = node.text
        action = etree.QName(root.tag).localname
        # 从命名空间提取服务名: urn:schemas-upnp-org:service:AVTransport:1 → AVTransport
        ns = etree.QName(root.tag).namespace
        service = ns.split(":")[3] if ns else ""
        method = f"{service}_{action}"
        # 投屏后 2 秒内控制点的探测动作（Get*）也要进 INFO：只打 DEBUG 时，
        # 现场只能看到 SetURI 后紧跟着 Stop，无从知道中间问了什么
        if time.time() - self._last_set_uri_time < 2.0:
            logger.info(f"SOAP: {method} from {caller_ip} params={param}")
        else:
            logger.debug(f"SOAP: {method} params={param}")
        res = {}
        service_type = Service.get(service)
        if action not in service_type.actions:
            logger.warning(f"Unknown action: {service}.{action}")
            return self._build_fault(401, f'Invalid action: {action}')
        if hasattr(self, method):
            data = {}
            input = service_type.actions[action].input
            for arg in input:
                raw = param.get(arg.name)
                data[arg.name] = Argument(arg.name, arg.state, raw)
                if raw is None:
                    continue
                try:
                    value = self.coerce_state_value(arg.state, raw)
                except SoapFault as e:
                    # 归一化失败只退回旧行为（原样写入），不该因此拒掉一次正常控制
                    logger.debug(f"Cannot normalize {arg.state}={raw!r}: {e}")
                    value = raw
                self.set_state(arg.state, value)
            try:
                res = getattr(self, method)(data)
            except SoapFault as e:
                logger.warning(
                    f"Action {method} fault {e.error_code}: {e.error_description}")
                return self._build_fault(e.error_code, e.error_description)
            except Exception as e:
                error_msg = str(e)
                if "blacklisted" in error_msg or "rejected" in error_msg:
                    logger.warning(f"Action {method} rejected: {error_msg}")
                    return self._build_fault(701, error_msg)
                raise
        else:
            output = service_type.actions[action].output
            for arg in output:
                res[arg.name] = self.state_list[arg.state].value
        if method not in ['ConnectionManager_GetProtocolInfo', 'AVTransport_GetPositionInfo', 'AVTransport_GetTransportInfo']:
            logger.debug(f"res: {res}")

        # build response xml
        ns = 'http://schemas.xmlsoap.org/soap/envelope/'
        encoding = 'http://schemas.xmlsoap.org/soap/encoding/'
        root = etree.Element(etree.QName(ns, 'Envelope'), nsmap={'s': ns})
        root.attrib[f'{{{ns}}}encodingStyle'] = encoding
        body = etree.SubElement(root, etree.QName(ns, 'Body'), nsmap={'s': ns})
        response = etree.SubElement(body,
                                    etree.QName(
                                        service_type.namespace, f'{action}Response'),
                                    nsmap={'u': service_type.namespace})
        for key in res:
            prop = etree.SubElement(response, key)
            prop.text = str(res[key])
        return etree.tostring(root, encoding="UTF-8", xml_declaration=False)

    def _build_fault(self, error_code: int, error_description: str) -> bytes:
        """构造 UPnP SOAP Fault（控制端能读到 errorCode，而不是一个裸 HTTP 500）"""
        ns = 'http://schemas.xmlsoap.org/soap/envelope/'
        ns_upnp = 'urn:schemas-upnp-org:control-1-0'
        root = etree.Element(etree.QName(ns, 'Envelope'), nsmap={'s': ns})
        body = etree.SubElement(root, etree.QName(ns, 'Body'), nsmap={'s': ns})
        fault = etree.SubElement(body, etree.QName(ns, 'Fault'))
        etree.SubElement(fault, 'faultcode').text = 's:Client'
        etree.SubElement(fault, 'faultstring').text = 'UPnPError'
        detail = etree.SubElement(fault, 'detail')
        upnp_error = etree.SubElement(detail, etree.QName(ns_upnp, 'UPnPError'))
        etree.SubElement(upnp_error, etree.QName(ns_upnp, 'errorCode')).text = str(error_code)
        etree.SubElement(upnp_error, etree.QName(ns_upnp, 'errorDescription')).text = error_description
        return etree.tostring(root, encoding="UTF-8", xml_declaration=False)

    def coerce_state_value(self, name: str, raw):
        """按 SCPD 声明的 dataType + allowedValueRange 归一化入站值

        XML 里 Volume 是 ui2、0-100，但控制端发的是字符串（安卓音量键会发 '45.5'
        这种小数），原样 `int()` 会抛 ValueError 冒成 HTTP 500，原样存进 state 又
        会让「'50' != 50」永远成立、每次控制都重发一遍 NOTIFY。
        """
        state = self.state_list.get(name)
        if state is None:
            return raw
        if state.datatype == DataType.string:
            return raw
        if raw is None:
            raise SoapFault(402, f'Missing argument: {name}')
        if state.datatype == DataType.boolean:
            if isinstance(raw, bool):
                return raw
            token = str(raw).strip().lower()
            if token in _TRUE_TOKENS:
                return True
            if token in _FALSE_TOKENS:
                return False
            raise SoapFault(402, f'Bad boolean value for {name}: {raw!r}')
        if isinstance(raw, bool):
            number = int(raw)
        elif isinstance(raw, (int, float)):
            number = raw
        else:
            token = str(raw).strip()
            if not token:
                raise SoapFault(402, f'Empty value for {name}')
            try:
                number = float(token)
            except ValueError:
                raise SoapFault(402, f'Bad numeric value for {name}: {raw!r}')
        # 本项目 SCPD 里的数值状态变量全是整数型（i2/ui2/i4/ui4）：取整后钳制
        number = int(round(number))
        if state.minimum is not None:
            number = max(state.minimum, number)
        if state.maximum is not None:
            number = min(state.maximum, number)
        return number

    def set_state(self, name: str, value) -> None:
        """Set DLNA state which defined by xml file"""
        # update states which will send to DLNA Client
        if name in SERVICE_STATE_OBSERVED['AVTransport'] or \
                name in SERVICE_STATE_OBSERVED['RenderingControl']:
            logger.debug(f"setState: {name} {value}")
            # When some states change, the DLNA client needs to be notified immediately
            # We put this kind of state into state_queue, waiting to be sent to client.
            self.state_queue.put((name, value))

            # 触发回调
            if self._on_state_change:
                self._on_state_change(name, value)

            # 附加监听器逐个通知；单个监听器出错不能影响推送
            for listener in list(self._state_listeners):
                try:
                    listener(name, value)
                except Exception as e:
                    logger.error(f"state listener error: {e}")

        # update other states
        if name in self.state_list and self.state_list[name].value != value:
            self.state_list[name].value = value
        if name == 'TransportState':
            # GetCurrentTransportActions 是控制点判断「现在能不能 Play」的依据；
            # 恒为空会让部分控制点认为渲染器不可控，SetURI 后直接 Stop 退出
            actions = {
                'STOPPED': 'Play,Stop,Seek',
                'PLAYING': 'Pause,Stop,Seek',
                'PAUSED_PLAYBACK': 'Play,Pause,Stop,Seek',
                'TRANSITIONING': 'Stop',
                'NO_MEDIA_PRESENT': '',
            }.get(value, '')
            self.set_state('CurrentTransportActions', actions)

    def get_state(self, name: str):
        """Get DLNA state"""
        if name in self.state_list:
            return self.state_list[name].value
        return ''

    def start(self):
        """Start render thread"""
        if self.running:
            return

        self.running = True
        self.event_thread = threading.Thread(target=self.event, daemon=True)
        self.event_thread.start()
        self.set_state_stop()

    def stop_event_thread(self):
        """Stop render thread"""
        self.running = False

    # The following method names are defined by the XML file

    def RenderingControl_SetVolume(self, data):
        volume = self.coerce_state_value('Volume', data['DesiredVolume'].value)
        logger.info(f"SetVolume: {volume}")
        if self._renderer:
            self._renderer.set_media_volume(volume)
        return {}

    def RenderingControl_SetMute(self, data):
        mute_val = self.coerce_state_value('Mute', data['DesiredMute'].value)
        logger.info(f"SetMute: {mute_val}")
        if self._renderer:
            self._renderer.set_media_mute(mute_val)
        return {}

    def AVTransport_SetAVTransportURI(self, data):
        # ── 设备确认检查 ──
        if self._device_guard and self._caller_ip:
            status = self._device_guard.check(self._caller_ip)
            if status == "blacklisted":
                logger.warning(f"Blocked blacklisted device: {self._caller_ip}")
                raise Exception("Device blacklisted")
            elif status == "pending":
                pending = self._device_guard.create_pending_request(self._caller_ip)
                approved = self._device_guard.wait_for_confirm(pending)
                if not approved:
                    logger.warning(f"Cast rejected by user: {self._caller_ip}")
                    # 拒绝后重置状态，确保控制器轮询时看到"无媒体"
                    self.set_state('TransportState', 'STOPPED')
                    self.set_state('TransportStatus', 'OK')
                    raise Exception("Cast rejected by user")

        uri = data['CurrentURI'].value
        logger.info(f"SetAVTransportURI: {uri} (caller {self._caller_ip})")
        self._last_set_uri_time = time.time()
        self._last_set_uri_caller = self._caller_ip
        self.set_state_url(uri)
        title = "HanCast"
        # 不少控制器（含本项目的 Windows 端）会发空 DIDL，标签值甚至为 None；
        # 直接 .encode() 抛 AttributeError，把一次正常投屏记成两条 ERROR
        raw_meta = data['CurrentURIMetaData'].value
        if raw_meta:
            try:
                meta = etree.fromstring(raw_meta.encode())
                title_xml = meta.find('.//{{{}}}title'.format(meta.nsmap['dc']))
                if title_xml is not None and title_xml.text is not None:
                    title = title_xml.text
                metadata = etree.tostring(
                    meta, encoding="UTF-8", xml_declaration=False)
                self.set_state('CurrentTrackMetaData', metadata.decode())
            except Exception as e:
                logger.warning(f"Unparsable CurrentURIMetaData: {e}")
                self.set_state('CurrentTrackMetaData', raw_meta)
        self.set_state('CurrentTrackTitle', title)
        self.set_state('CurrentTrackURI', uri)
        self.set_state('RelativeTimePosition', '00:00:00')
        self.set_state('AbsoluteTimePosition', '00:00:00')
        self.set_state('CurrentTrackDuration', '00:00:00')
        self.set_state('CurrentMediaDuration', '00:00:00')
        # 控制点可能在 SetURI 后立刻 GetMediaInfo/GetPositionInfo 核对媒体是否装上，
        # NrTracks=0、Track=0、PlayMedium='None' 会被当成「没媒体」而放弃投屏
        self.set_state('NumberOfTracks', 1)
        self.set_state('CurrentTrack', 1)
        self.set_state('PlaybackStorageMedium', 'NETWORK')
        # 标准 DLNA 流程: SetAVTransportURI → PAUSED_PLAYBACK → Play → PLAYING
        # 抖音/乐播SDK 依赖状态从 PAUSED_PLAYBACK 转换到 PLAYING 的事件通知
        # 来确认投屏成功，直接设为 PLAYING 会导致控制层状态机无法推进
        self.set_state('TransportState', 'PAUSED_PLAYBACK')
        self.set_state('TransportStatus', 'OK')
        # 调用渲染器加载媒体并自动播放
        if self._renderer:
            # 先设置标题，再加载 URL，确保 Lua 脚本在 file-loaded 之前收到标题
            self._renderer.set_media_title(title)
            # http-header-fields 是 mpv 全局属性，NVA 会话设过 B 站 Referer/UA，
            # 普通 DLNA 投屏前必须清掉，否则请求会带上无关的防盗链头
            self._renderer.set_media_http_headers({})
            self._renderer.set_media_url(uri, recast_source=True)
            self._renderer.set_media_resume()
        return {}

    def AVTransport_Play(self, data):
        logger.info("Play")
        if self._renderer:
            self._renderer.set_media_resume()
        self.set_state('TransportState', 'PLAYING')
        self.set_state('TransportStatus', 'OK')
        return {}

    def AVTransport_Pause(self, data):
        logger.info("Pause")
        if self._renderer:
            self._renderer.set_media_pause()
        self.set_state('TransportState', 'PAUSED_PLAYBACK')
        return {}

    def AVTransport_Seek(self, data):
        target = data['Target']
        logger.info(f"Seek: {target.value}")

        # ── Seek(0) 防抖 ──
        # 乐播/抖音等投屏控制器在 Play 之后会发送 Seek(0:00:00) "确认从头播放"，
        # 但此时媒体已经开始播放，Seek(0) 会把进度拉回起点。
        # 如果 Seek 目标是 00:00:00 且距离 SetAVTransportURI 不超过 10 秒，则忽略。
        elapsed = time.time() - self._last_set_uri_time
        if target.value in ('0:00:00', '00:00:00') and elapsed < 10:
            logger.info(f"Ignore redundant Seek(0) from controller "
                        f"({elapsed:.1f}s after SetAVTransportURI)")
            return {}

        if self._renderer:
            self._renderer.set_media_position(target.value)
        self.set_state('RelativeTimePosition', target.value)
        self.set_state('AbsoluteTimePosition', target.value)
        return {}

    def AVTransport_Stop(self, data):
        # 部分控制点（抖音/字节系 SDK 的 Stop-before-Set，以及把 Stop 与 Set 并发
        # 下发的视频 App）会让 Stop 在 Set 之后几毫秒才到；此时媒体刚 loadfile，
        # 直接停掉会让对端以为投屏失败并无限重试。忽略同一控制点紧随 Set 的 Stop。
        elapsed = time.time() - self._last_set_uri_time
        if elapsed < 0.5 and self._caller_ip == self._last_set_uri_caller:
            logger.info(f"Ignore Stop {elapsed * 1000:.0f}ms after "
                        f"SetAVTransportURI from {self._caller_ip}")
            return {}
        logger.info("Stop")
        if self._renderer:
            self._renderer.set_media_stop()
        self.set_state('TransportState', 'STOPPED')
        return {}

    # The following methods are usually used to update the states of
    # DLNA Renderer according to the status obtained from the player.

    def set_state_position(self, data: str):
        self.set_state('RelativeTimePosition', data)
        self.set_state('AbsoluteTimePosition', data)

    def set_state_duration(self, data: str):
        self.set_state('CurrentTrackDuration', data)
        self.set_state('CurrentMediaDuration', data)

    def set_state_pause(self):
        self.set_state_transport('PAUSED_PLAYBACK')

    def set_state_play(self):
        self.set_state_transport('PLAYING')

    def set_state_stop(self):
        self.set_state_transport('STOPPED')

    def set_state_eof(self):
        self.set_state_transport('NO_MEDIA_PRESENT')

    def set_state_transport(self, data: str):
        self.set_state('TransportState', data)
        self.set_state('TransportStatus', 'OK')

    def set_state_transport_error(self):
        self.set_state('TransportState', 'STOPPED')
        self.set_state('TransportStatus', 'ERROR_OCCURRED')

    def set_state_mute(self, data):
        self.set_state('Mute', self.coerce_state_value('Mute', data))

    def set_state_volume(self, data):
        # mpv 允许 volume>100，但 DLNA 的 Volume 声明是 0-100，越界会让控制端滑条错乱
        self.set_state('Volume', self.coerce_state_value('Volume', data))

    def set_state_speed(self, data: str):
        self.set_state('TransportPlaySpeed', data)

    def set_state_display_subtitle(self, data: bool):
        self.set_state('DisplayCurrentSubtitle', data)

    def set_state_url(self, data: str):
        self.set_state('CurrentTrackURI', data)

    def get_state_title(self) -> str:
        return self.get_state('CurrentTrackTitle')

    def get_state_url(self) -> str:
        return self.get_state('CurrentTrackURI')

    def get_state_position(self) -> str:
        return self.get_state('RelativeTimePosition')

    def get_state_duration(self) -> str:
        return self.get_state('CurrentMediaDuration')

    def get_state_volume(self) -> int:
        return self.get_state('Volume')

    def get_state_mute(self) -> bool:
        return self.get_state('Mute')

    def get_state_transport_state(self) -> str:
        return self.get_state('TransportState')

    def get_state_transport_status(self) -> str:
        return self.get_state('TransportStatus')

    def get_state_speed(self) -> str:
        return self.get_state('TransportPlaySpeed')

    def get_state_display_subtitle(self) -> bool:
        return bool(self.get_state('DisplayCurrentSubtitle'))

    def _resolve_control_url(self):
        """解析设备的 AVTransport 控制地址

        设备描述并不固定在 /description.xml：TCL 电视（85T8G Max）只在根路径
        "/" 提供描述，硬编码路径拿到 404 的 HTML 错误页，控制地址解析不出来，
        之后每条 SOAP 都被静默跳过——电视一次都没收到投屏命令。
        因此以 SSDP LOCATION / 手动添加命中的 URL 为基准，再回退常见路径。
        """
        if not self._device:
            return
        self._control_url = None
        # 发现设备时已从描述文档取到控制地址，直接使用（手动添加/无描述设备再走探测）
        if getattr(self._device, "control_url", None):
            self._control_url = self._device.control_url
            return
        for desc_url in self._description_candidates():
            root = self._fetch_device_root(desc_url)
            if root is None:
                continue
            control_url = self._find_av_control_url(root, desc_url)
            if control_url:
                self._control_url = control_url
                logger.info(
                    f"Resolved control URL for {self._device.display_name}: "
                    f"{control_url} (description: {desc_url})")
                return
            logger.debug(f"Description at {desc_url} has no AVTransport service")
        logger.warning(
            f"Cannot resolve AVTransport control URL for "
            f"{self._device.ip}:{self._device.port} "
            f"(tried: {', '.join(self._description_candidates())})")

    def _try_resolve_control_url(self, retry_after: float = 15.0) -> bool:
        """控制地址缺失时低频重试（设备描述服务可能晚于投屏就绪）"""
        now = time.monotonic()
        if self._last_resolve_attempt and now - self._last_resolve_attempt < retry_after:
            return bool(self._control_url)
        self._last_resolve_attempt = now
        self._resolve_control_url()
        return bool(self._control_url)

    def refresh_device(self, device: Device) -> None:
        """替换设备信息并立即重解析控制地址"""
        self._device = device
        self._last_resolve_attempt = 0.0
        self._resolve_control_url()

    def _description_candidates(self) -> List[str]:
        """设备描述的可能地址，按可信度排序"""
        from urllib.parse import urljoin
        base = (self._device.location or "").strip()
        candidates: List[str] = []
        if base.lower().startswith("http"):
            candidates.append(base)
        hostport = f"{self._device.ip}:{self._device.port}"
        for path in ("/description.xml", "/root.xml", "/"):
            url = f"http://{hostport}{path}"
            if url not in candidates:
                candidates.append(url)
        if base.lower().startswith("http"):
            # LOCATION 带子路径时，设备常把描述文件放在同一目录下
            fallback = urljoin(base, "description.xml")
            if fallback not in candidates:
                candidates.append(fallback)
        return candidates

    def _fetch_device_root(self, url: str):
        """抓取并解析设备描述 XML，失败返回 None"""
        try:
            resp = requests.get(url, timeout=5, proxies=_NO_PROXY)
            if resp.status_code != 200 or not resp.content:
                logger.debug(
                    f"Description {url}: HTTP {resp.status_code}, "
                    f"{len(resp.content)} bytes")
                return None
            return etree.fromstring(resp.content)
        except etree.XMLSyntaxError as xml_err:
            logger.debug(f"Invalid XML from {url}: {xml_err}")
            return None
        except requests.RequestException as req_err:
            logger.debug(f"Cannot reach {url}: {req_err}")
            return None

    @staticmethod
    def _find_av_control_url(root, desc_url: str) -> Optional[str]:
        """从设备描述里取 AVTransport 的 controlURL（相对描述地址解析）"""
        from urllib.parse import urljoin
        ns = {"upnp": "urn:schemas-upnp-org:device-1-0"}
        for service in root.iter('{urn:schemas-upnp-org:device-1-0}service'):
            service_type = service.findtext('upnp:serviceType', '', ns)
            if 'AVTransport' not in service_type:
                continue
            control_url = service.findtext('upnp:controlURL', '', ns)
            if not control_url:
                continue
            # RFC3986 相对解析：'AVTransport/x/control' 相对描述所在目录，
            # '/AVTransport/x' 相对服务器根，绝对 URL 原样使用
            return urljoin(desc_url, control_url)
        return None

    def get_position_info(self) -> dict:
        """查询远程设备的播放进度 (GetPositionInfo)"""
        if not self._device:
            return {}
        try:
            result = self._send_action(
                NS_AVTRANSPORT, "GetPositionInfo",
                {"InstanceID": 0}
            )
            if result is None:
                return {}
            # 解析响应
            ns = "{urn:schemas-upnp-org:service:AVTransport:1}"
            info = {}
            for child in result.iter():
                tag = etree.QName(child.tag).localname
                if tag in ('TrackDuration', 'TrackMetaData', 'TrackURI',
                           'RelTime', 'AbsTime', 'Track', 'TrackCount'):
                    info[tag] = child.text
            logger.debug(f"GetPositionInfo: {info}")
            return info
        except Exception as e:
            logger.error(f"GetPositionInfo failed: {e}")
            return {}

    def get_transport_info(self) -> dict:
        """查询远程设备的传输状态 (GetTransportInfo)"""
        if not self._device:
            return {}
        try:
            result = self._send_action(
                NS_AVTRANSPORT, "GetTransportInfo",
                {"InstanceID": 0}
            )
            if result is None:
                return {}
            ns = "{urn:schemas-upnp-org:service:AVTransport:1}"
            info = {}
            for child in result.iter():
                tag = etree.QName(child.tag).localname
                if tag in ('CurrentTransportState', 'CurrentTransportStatus',
                           'CurrentSpeed'):
                    info[tag] = child.text
            logger.debug(f"GetTransportInfo: {info}")
            return info
        except Exception as e:
            logger.error(f"GetTransportInfo failed: {e}")
            return {}

    def get_volume_info(self) -> dict:
        """查询远程设备的音量 (GetVolume)"""
        if not self._device:
            return {}
        try:
            result = self._send_action(
                NS_RENDERING, "GetVolume",
                {"InstanceID": 0, "Channel": "Master"}
            )
            if result is None:
                return {}
            info = {}
            for child in result.iter():
                tag = etree.QName(child.tag).localname
                if tag == 'CurrentVolume':
                    info['Volume'] = child.text
            logger.debug(f"GetVolume: {info}")
            return info
        except Exception as e:
            logger.error(f"GetVolume failed: {e}")
            return {}

    def _send_action(self, service: str, action: str, params: dict):
        """发送 SOAP 请求；控制地址不可用时返回 None（调用方按需报错）"""
        if not self._control_url and not self._try_resolve_control_url():
            name = getattr(self._device, 'display_name', '?')
            logger.warning(f"No control URL for {name}, skip action: {action}")
            cast_failures.record(
                getattr(self._device, 'id', ''), name, "connect",
                f"控制地址解析不出来，{action} 没有发出去")
            return None

        logger.debug(f"SOAP OUT → {self._control_url} | {action} | params={params}")

        # 构建 SOAP XML
        envelope = etree.Element(
            "{http://schemas.xmlsoap.org/soap/envelope/}Envelope"
        )
        # TCL 85T8G Max 只认带 SOAP 1.1 encodingStyle 的信封：同一份 URI、同一份
        # DIDL，带上这个属性 SetAVTransportURI 稳定 200，去掉就稳定回 HTTP 500 且
        # body 为空（2026-10-13 交替各 3 轮，12/12 干净分离）。这就是「投屏到电视
        # 只成功过一次」的真根因——不是电视端服务退出，我们的报文它压根没接受。
        # 主流控制点（CyberLink 等）默认都带这条，补上对已工作的渲染端无影响。
        envelope.attrib[
            "{http://schemas.xmlsoap.org/soap/envelope/}encodingStyle"
        ] = "http://schemas.xmlsoap.org/soap/encoding/"
        body = etree.SubElement(
            envelope,
            "{http://schemas.xmlsoap.org/soap/envelope/}Body"
        )
        action_elem = etree.SubElement(
            body,
            f"{{{service}}}{action}"
        )

        for key, value in params.items():
            child = etree.SubElement(action_elem, key)
            child.text = str(value)

        xml_data = etree.tostring(envelope, xml_declaration=True, encoding="utf-8")

        headers = {
            "Content-Type": 'text/xml; charset="utf-8"',
            "SOAPAction": f'"{service}#{action}"',
        }

        started = time.time()
        try:
            response = requests.post(
                self._control_url,
                data=xml_data,
                headers=headers,
                timeout=5,
                proxies=_NO_PROXY,
            )
            response.raise_for_status()
        except requests.RequestException as e:
            # DLNA 的失败原因只写在 SOAP Fault 正文里（error code 713=参数非法、
            # 707=URI 不可用…），丢掉正文就等于只剩「电视拒绝播放」这种无信息报错
            resp = getattr(e, "response", None)
            fault = (resp.text or "")[:300].replace("\n", " ") if resp is not None else ""
            elapsed_ms = int((time.time() - started) * 1000)
            logger.error(
                f"SOAP {action} failed to {self._control_url} after {elapsed_ms}ms: {e} "
                f"request={xml_data.decode('utf-8', 'replace')[:200]} "
                f"fault={fault}")
            # 失败进台账：面板默认 INFO，事后能回看是哪台设备、卡在哪一步
            cast_failures.record(
                getattr(self._device, 'id', ''),
                getattr(self._device, 'display_name', ''),
                _ACTION_STAGE.get(action, "cast"),
                f"{e} | {fault}" if fault else str(e),
                self._control_url or "")
            if resp is not None and resp.status_code >= 500:
                name = getattr(self._device, "display_name", "设备")
                raise RendererUnresponsive(
                    f"{name} 的 DLNA 控制服务返回 HTTP {resp.status_code}："
                    f"电视端的投屏服务可能已退出，请在电视上打开"
                    f"「多屏互动/无线投屏/DLNA」应用或重启电视后重试") from e
            raise

        elapsed_ms = int((time.time() - started) * 1000)
        # 出站动作收成 INFO 一行：过去只有 DEBUG，面板默认 INFO 看不到，
        # COMP-005（电视不拉流）就只能靠手搓 SOAP 矩阵排查。
        logger.info(
            f"SOAP OUT ← {response.status_code} | {action} | "
            f"{getattr(self._device, 'display_name', '?')} | {elapsed_ms}ms")
        return etree.fromstring(response.content)


class DataType:
    boolean = 'boolean'
    i2 = 'i2'
    ui2 = 'ui2'
    i4 = 'i4'
    ui4 = 'ui4'
    string = 'string'


class StateVariable:
    """The state of render"""

    def __init__(self, name, send_events, datatype, service):
        self.name = name
        self.sendEvents = True if send_events == 'yes' else False
        self.datatype = datatype
        self.minimum = None
        self.maximum = None
        self.allowedValueList = None
        self.value = '' if self.datatype == 'string' else 0
        self.service = service

    def set_value(self, value):
        self.value = value

    def set_allowed_value_list(self, values):
        self.allowedValueList = values
        if 'NOT_IMPLEMENTED' in values:
            self.value = 'NOT_IMPLEMENTED'

    def set_allowed_value_range(self, minimum, maximum):
        self.minimum = minimum
        self.maximum = maximum


class Argument:
    def __init__(self, name, state, value=None):
        self.name = name
        self.state = state
        self.value = value


class Action:
    """Operations supported by render."""

    def __init__(self, name, input, output):
        self.name = name
        self.input = input
        self.output = output
