"""
DLNA 描述服务器

提供 description.xml 和 DLNA SOAP 服务
"""

import os
import uuid
import logging
import threading
from html import escape
from http.server import HTTPServer, BaseHTTPRequestHandler
from socketserver import ThreadingMixIn, TCPServer
from urllib.parse import urlsplit

from .nva import constants as nva_constants
from .nva import http as nva_http
from ..params import get as param
from ..utils.config import DEFAULT_PROTOCOL, PROTOCOL_NVA
from ..utils.platform_info import build_server_info

# DLNA 协议的设备身份（改造前对外的那套）。切换协议只换描述内容，
# UDN 与 /description.xml 路径不变，所以对局域网仍然是同一台设备。
DLNA_BRAND = {
    "{manufacturer}": "HanCast",
    "{manufacturer_url}": "https://github.com/pingod/HanCast",
    "{model_description}": "AVTransport Media Renderer",
    "{model_name}": "HanCast",
    "{model_url}": "https://github.com/pingod/HanCast",
}

logger = logging.getLogger("hancast.dlna.server")

# SOAP 控制请求的字节上限，给 DLNA 的 DIDL-Lite 元数据预留空间。
MAX_CONTROL_BODY_BYTES = 256 * 1024


class DLNAHandler(BaseHTTPRequestHandler):
    """DLNA HTTP 处理器

    使用 HTTP/1.0 以确保与各种 DLNA 控制器的兼容性。
    同时承担电视端（NVA/1.0）的 HTTP 入口：请求行解析、SETUP 族与 SOAP GetAppInfo。
    """


    # 类变量，由外部设置
    friendly_name = "HanCast"
    usn = "uuid:test"
    ip = "127.0.0.1"
    port = 8080
    xml_dir = ""
    command_handler = None
    # 应用版本，由 ServerHandler.start() 从 Config 注入
    app_version = "0.0.0"
    nva_service = None
    # 服务器信息，格式: {OS}/{OSVersion} UPnP/1.0 {App}/{AppVersion}
    #
    # 这里只用占位，实际值在 `start()` 里按运行平台和真实版本号组装。
    # 之前硬编码成 "Windows/10 UPnP/1.0 HanCast/2.0"，导致 macOS/Linux
    # 上向控制点谎报操作系统，版本号也永远停在 2.0。
    server_info = ""

    def parse_request(self) -> bool:
        """接受 NVA/1.0 请求行；其他请求交回标准 HTTP 解析"""
        result = nva_http.parse_request(self)
        if result is None:
            return super().parse_request()
        return result

    def do_GET(self):
        """处理 GET 请求

        只有一台设备、一份描述：/description.xml 的内容随投屏协议切换（NVA 小电视
        或 DLNA 渲染器），标准 DLNA 服务声明在两套身份里都在，供对端解析。
        """
        path = urlsplit(self.path).path
        if path == '/description.xml':
            self._handle_description()
        elif path.startswith('/dlna/'):
            self._handle_scpdxml(path)
        elif path == '/':
            self._handle_index()
        else:
            self.send_error(404)

    def do_SETUP(self):
        """电视端建立投屏长连接"""
        nva_http.handle_handoff(self, 'SETUP')

    def do_RESTORE(self):
        nva_http.handle_handoff(self, 'RESTORE')

    def do_STARTRESTORE(self):
        nva_http.handle_handoff(self, 'STARTRESTORE')

    def do_SUBSCRIBE(self):
        """处理 SUBSCRIBE 请求 (事件订阅)

        RENEW (SID 存在) 与 ADD (CALLBACK 存在) 的 TIMEOUT 都必须回
        `Second-{timeout}`：UPnP 规范定义的是 time-out header value，
        `Second-N` 与 `infinite` 是仅有的两种合法形式。此前 RENEW 路径
        直接把整数塞进响应头，违反规范且部分控制点会解析失败。
        """
        logger.info(f"SUBSCRIBE: {self.path}")

        # 从路径提取服务名 (如 /AVTransport/event → AVTransport)
        service = self.path.strip('/').split('/')[0] if self.path.strip('/') else ''

        if service == 'NirvanaControl':
            if self._protocol() != PROTOCOL_NVA:
                self.send_error(404)
                return
            # 电视端的订阅只是走个形式：状态由二进制长连接推送，回一个 SID 即可
            self.send_response(200)
            self.send_header('SID', f'uuid:{uuid.uuid4()}')
            self.send_header('TIMEOUT', 'Second-1800')
            self.send_header('Content-Length', '0')
            self.end_headers()
            return

        sid_header = self.headers.get('SID')
        callback_header = self.headers.get('CALLBACK')
        timeout_header = self.headers.get('TIMEOUT', '').strip().lower()
        if timeout_header in ('', 'second-infinite'):
            timeout = 1800
        else:
            seconds = timeout_header.removeprefix('second-')
            try:
                timeout = int(seconds) if seconds.isascii() and seconds.isdecimal() else None
            except ValueError:
                timeout = None
            if timeout is None:
                self.send_error(400, "Invalid subscription timeout")
                return

        if sid_header:
            # 续订
            logger.info(f"RENEW SUBSCRIBE: service={service} SID={sid_header}")
            if self.command_handler and hasattr(self.command_handler, 'protocol'):
                res = self.command_handler.protocol.renew_subscribe(sid_header, timeout)
                if res != 200:
                    logger.error(f"RENEW SUBSCRIBE: cannot find SID {sid_header}")
                    self.send_error(412)
                    return
            self.send_response(200)
            self.send_header('SID', sid_header)
            self.send_header('TIMEOUT', f'Second-{timeout}')
            self.send_header('Content-Length', '0')
            self.end_headers()
        elif callback_header:
            # 新订阅
            import re
            suburl_match = re.findall(r"<(.*?)>", callback_header)
            if suburl_match:
                suburl = suburl_match[0]
                logger.info(f"ADD SUBSCRIBE: service={service} CALLBACK={suburl}")
                if self.command_handler and hasattr(self.command_handler, 'protocol'):
                    res = self.command_handler.protocol.add_subscribe(
                        service, suburl, timeout)
                    self.send_response(200)
                    self.send_header('SID', res['SID'])
                    self.send_header('TIMEOUT', res['TIMEOUT'])
                    self.send_header('Content-Length', '0')
                    self.end_headers()
                else:
                    logger.error("SUBSCRIBE: no protocol handler")
                    self.send_error(503, "Service not ready")
            else:
                logger.error(f"SUBSCRIBE: invalid CALLBACK format: {callback_header}")
                self.send_error(412)
        else:
            logger.error("SUBSCRIBE: missing both SID and CALLBACK")
            self.send_error(412)

    def do_UNSUBSCRIBE(self):
        """处理 UNSUBSCRIBE 请求 (取消订阅)"""
        logger.info(f"UNSUBSCRIBE: {self.path}")
        sid_header = self.headers.get('SID')
        if sid_header:
            logger.info(f"REMOVE SUBSCRIBE: SID={sid_header}")
            if self.command_handler and hasattr(self.command_handler, 'protocol'):
                self.command_handler.protocol.remove_subscribe(sid_header)
            self.send_response(200)
            self.send_header('Content-Length', '0')
            self.end_headers()
        else:
            logger.error("UNSUBSCRIBE: missing SID")
            self.send_error(412)

    def do_POST(self):
        """处理 POST 请求 (SOAP) — 委托给 DLNAProtocol.call() 处理"""
        # 先在 try 外置好取证用的三个变量：异常分支的日志要点名「谁发的、
        # 发的什么动作」，而它们在 try 内部才逐个赋值，不预置就得写 `'x' in dir()`
        # 这种判存逻辑，读起来更费劲。
        caller_ip = getattr(self, 'client_address', ('',))[0]
        soap_action = ''
        body = b''
        content_lengths = self.headers.get_all('Content-Length', ['0'])
        declared_length = content_lengths[0].strip(' \t')
        if ('Transfer-Encoding' in self.headers or len(content_lengths) != 1
                or not declared_length.isascii() or not declared_length.isdecimal()):
            self.send_error(400, "Invalid control request framing")
            return

        declared_length = declared_length.lstrip('0') or '0'
        max_body = int(float(param("media.max_soap_body_kb")) * 1024)
        if (len(declared_length) > len(str(max_body))
                or int(declared_length) > max_body):
            self.send_error(413)
            return

        try:
            body = self.rfile.read(int(declared_length))

            # 解析 SOAP action
            soap_action = self.headers.get('SOAPAction', '')
            logger.debug(f"SOAP Action: {soap_action}")
            logger.debug(f"SOAP Body: {body.decode('utf-8', errors='ignore')}")

            # 两个口子共用一个端口：发给 NirvanaControl 的 SOAP 由 NVA 服务回答，
            # 其余（AVTransport/RenderingControl/ConnectionManager）交给 DLNA 协议层。
            nva = self.nva_service
            if nva is not None and nva.owns_soap(soap_action, self.path):
                # 电视端 App 用 SOAP GetAppInfo 确认设备身份
                response = nva.soap_reply(soap_action)
            elif self.command_handler and hasattr(self.command_handler, 'protocol'):
                response = self.command_handler.protocol.call(body, caller_ip=caller_ip)
            else:
                logger.warning("No protocol handler available for SOAP")
                self.send_error(503, "Service not ready")
                return

            # 发送响应，必须包含 Content-Length 以确保客户端能正确解析
            self.send_response(200)
            self.send_header('Content-Type', 'text/xml; charset="utf-8"')
            self.send_header('EXT', '')
            self.send_header('Content-Length', str(len(response)))
            self.end_headers()
            self.wfile.write(response)

        except Exception as e:
            # 兜底。畸形信封已在 DLNAProtocol.call() 里收成 SOAP Fault（§5.4），
            # 走到这里说明是信封之外的意外：读流失败、协议层没就绪、响应写不出去。
            #
            # 这条日志必须自带取证：2026-10-25 现场出现过「投不上」，日志里只有
            # 一句 `SOAP error: <lxml 原文>`——Action 和 Body 当时只落在 debug，
            # 而面板默认 INFO（logs.tail_mb 那段），事后既不知道是哪个控制点发的、
            # 也不知道它发了什么，只能拿报错的列号反推报文形态。
            # 正文只截前 200 字符，不整段落盘（DIDL 里可能带 URL 与标题）。
            preview = body[:200].decode('utf-8', errors='replace')
            logger.error(
                f"SOAP request failed from {caller_ip}: {e} "
                f"[action={soap_action!r} path={self.path!r} "
                f"bytes={len(body)} body_prefix={preview!r}]")
            self.send_error(500, str(e))

    def _handle_description(self):
        """返回设备描述 XML：一台设备，内容随当前投屏协议切换。

        NVA：Bilibili 品牌 + NirvanaControl，manufacturer 必须是 Bilibili Inc.；
        DLNA：HanCast 品牌 + 3 个标准服务。模板自带的 dlna:X_DLNADOC 和 3 个
        标准 DLNA 服务声明在两套身份里都保留，缺了会被当成非标准设备。
        """
        try:
            xml_path = os.path.join(self.xml_dir, 'Description.xml')
            with open(xml_path, 'r', encoding='utf-8') as f:
                xml = f.read()

            # 替换模板变量 (使用 replace 而不是 format，避免命名空间冲突)
            # friendly_name 来自用户设置，必须 XML 转义，否则含 & < > 等字符时
            # 生成的 description.xml 非法，DLNA 控制器会解析失败
            replacements = {
                '{uuid}': self.usn,
                '{friendly_name}': escape(self._device_name()),
                '{model_number}': escape(self._version()),
                '{serial_num}': '1024',
                '{header_extra}': '',
                '{service_extra}': '',
            }
            if self._protocol() == PROTOCOL_NVA:
                replacements['{header_extra}'] = nva_constants.DEVICE_HEADER_EXTRA
                replacements['{service_extra}'] = nva_constants.DEVICE_SERVICE_EXTRA
                replacements.update(nva_constants.DEVICE_BRAND)
            else:
                replacements.update(DLNA_BRAND)

            for key, value in replacements.items():
                xml = xml.replace(key, value)

            self._respond_xml(xml.encode('utf-8'))

        except Exception as e:
            logger.error(f"Error serving description.xml: {e}")
            self.send_error(500)

    def _config(self):
        return getattr(self.command_handler, 'config', None)

    def _protocol(self) -> str:
        config = self._config()
        return config.get_protocol() if config is not None else DEFAULT_PROTOCOL

    def _version(self) -> str:
        config = self._config()
        return config.get_version() if config is not None else self.app_version

    def _device_name(self) -> str:
        """设备名：NVA 必须带「我的小电视」前缀，DLNA 用用户设置的名字。"""
        config = self._config()
        if config is None:
            return self.friendly_name
        if config.get_protocol() == PROTOCOL_NVA:
            return config.get_nva_name()
        return config.get_friendly_name() or self.friendly_name or 'HanCast'

    def _handle_scpdxml(self, path: str):
        """处理 SCPDXML 服务描述文件请求

        DLNA 控制器在获取 description.xml 后，会根据其中的 <SCPDURL>
        请求服务描述 XML（如 /dlna/AVTransport.xml）。
        这些文件是 UPnP 设备必须提供的，缺失会导致控制器放弃设备。
        """
        try:
            # path: /dlna/AVTransport.xml -> filename: AVTransport.xml
            filename = path.split('/')[-1]
            if filename == 'NirvanaControl.xml':
                # 电视端服务的 SCPD 由协议层提供，不落文件；只有 NVA 身份才暴露
                if self._protocol() != PROTOCOL_NVA:
                    self.send_error(404)
                    return
                self._respond_xml(nva_constants.NVA_SCPD)
                return
            # 标准 DLNA 服务的 SCPD：单份描述里同时声明了 MediaRenderer 的三个
            # 标准服务，B 站 App 和普通 DLNA 控制点都会来取。
            # 安全检查：只允许已知的 XML 文件
            allowed_files = {'AVTransport.xml', 'RenderingControl.xml', 'ConnectionManager.xml'}
            if filename not in allowed_files:
                self.send_error(404, "Unknown service description")
                return

            xml_path = os.path.join(self.xml_dir, filename)
            if not os.path.exists(xml_path):
                logger.error(f"SCPDXML not found: {xml_path}")
                self.send_error(404, "Service description not found")
                return

            with open(xml_path, 'r', encoding='utf-8') as f:
                xml = f.read()

            self._respond_xml(xml.encode('utf-8'))

        except Exception as e:
            logger.error(f"Error serving SCPDXML: {e}")
            self.send_error(500)

    def _respond_xml(self, xml_bytes: bytes):
        """返回 XML 响应（设备描述与 SCPD 共用）"""
        self.send_response(200)
        self.send_header('Content-Type', 'text/xml; charset="utf-8"')
        self.send_header('Server', self.server_info)
        self.send_header('Content-Length', str(len(xml_bytes)))
        self.end_headers()
        self.wfile.write(xml_bytes)

    def _handle_index(self):
        """返回首页"""
        # 注意：不能用 str.format —— friendly_name 含花括号时会崩溃
        html = (
            "<!DOCTYPE html>\n"
            "<html>\n"
            "<head>\n"
            "    <title>HanCast {version}</title>\n"
            "    <style>\n"
            "        body { font-family: sans-serif; text-align: center; padding: 50px; }\n"
            "        h1 { color: #333; }\n"
            "        p { color: #666; }\n"
            "    </style>\n"
            "</head>\n"
            "<body>\n"
            "    <h1>HanCast {version}</h1>\n"
            "    <p>DLNA Media Renderer</p>\n"
            "    <p>Device: {name}</p>\n"
            "    <p><a href=\"/description.xml\">Device Description (XML)</a></p>\n"
            "</body>\n"
            "</html>\n"
        ).replace("{version}", escape(self._version())).replace("{name}", escape(self._device_name()))

        self.send_response(200)
        self.send_header('Content-Type', 'text/html; charset="utf-8"')
        html_bytes = html.encode('utf-8')
        self.send_header('Content-Length', str(len(html_bytes)))
        self.end_headers()
        self.wfile.write(html_bytes)

    def log_message(self, format, *args):
        """重写日志方法"""
        logger.debug(format % args)


class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
    """支持并发请求的 HTTP 服务器

    DLNA 控制器可能同时发送多个请求（description.xml + SCPDXML + SOAP），
    单线程 HTTPServer 会导致请求排队，甚至超时。
    ThreadingHTTPServer 为每个请求创建独立线程，避免阻塞。
    """
    daemon_threads = True

    def server_bind(self):
        """绑定后不做 ``socket.getfqdn()`` 反查

        标准库 ``HTTPServer.server_bind`` 会 ``socket.getfqdn(host)``（反向 DNS）。
        macOS 的 mDNSResponder/DNS 慢、断网或 VPN 刚起时这一步能阻塞几十秒，
        而 sidecar 是**同步**启动的：应用会停在「正在启动」，CI 的 20 秒冒烟
        测试直接判失败（2026-11-15 v2.4.14 的 macos-arm64 作业就是这么红的）。
        UPnP 的 SERVER 头由 ``build_server_info()`` 生成，不读 ``server_name``，
        跳过反查没有任何副作用。
        """
        TCPServer.server_bind(self)
        host, port = self.server_address[:2]
        self.server_name = str(host)
        self.server_port = port


class DLNAServer:
    """DLNA 描述服务器"""

    def __init__(self, friendly_name: str, usn: str, ip: str, port: int = 8080,
                 version: str = "0.0.0"):
        self.friendly_name = friendly_name
        self.usn = usn
        self.ip = ip
        self.port = port
        self.version = version
        self._server: HTTPServer = None
        self._thread: threading.Thread = None
        self._command_handler = None
        self._nva_service = None

        # XML 目录
        self.xml_dir = os.path.join(os.path.dirname(__file__), '..', 'xml')

    def set_command_handler(self, handler):
        """设置命令处理器"""
        self._command_handler = handler

    def set_nva_service(self, service):
        """设置电视端（NVA）服务；传 None 表示当前是 DLNA 协议。

        同时写类变量：协议热切换时不用重启 HTTP 服务，下一个请求就按新身份处理。
        """
        self._nva_service = service
        DLNAHandler.nva_service = service

    def start(self):
        """启动服务器"""
        # 设置处理器的类变量
        DLNAHandler.friendly_name = self.friendly_name
        DLNAHandler.usn = self.usn
        DLNAHandler.ip = self.ip
        DLNAHandler.port = self.port
        DLNAHandler.xml_dir = self.xml_dir
        DLNAHandler.command_handler = self._command_handler
        DLNAHandler.app_version = self.version
        DLNAHandler.server_info = build_server_info(self.version)
        DLNAHandler.nva_service = self._nva_service

        try:
            self._server = ThreadingHTTPServer(('0.0.0.0', self.port), DLNAHandler)
            self._thread = threading.Thread(
                target=self._server.serve_forever,
                daemon=True
            )
            self._thread.start()
            logger.info(f"DLNA server started on port {self.port}")
        except OSError as e:
            # 10048: 端口被占用；10013: 无权限绑定该地址（防火墙策略等）。
            # 统一回退到随机端口，避免整个 sidecar 因端口冲突而崩溃。
            logger.warning(
                f"Bind port {self.port} failed (errno={e.errno}), trying random port")
            try:
                self._server = ThreadingHTTPServer(('0.0.0.0', 0), DLNAHandler)
                self.port = self._server.server_address[1]
                self._thread = threading.Thread(
                    target=self._server.serve_forever,
                    daemon=True
                )
                self._thread.start()
                logger.info(f"DLNA server started on port {self.port}")
            except OSError as e2:
                logger.error(f"Failed to bind any port for DLNA server: {e2}")
                raise

    def stop(self):
        """停止服务器"""
        if self._server:
            self._server.shutdown()
            logger.info("DLNA server stopped")

    def get_port(self) -> int:
        """获取服务器端口"""
        return self.port
