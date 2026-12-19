from dataclasses import dataclass, field, asdict
from typing import Optional
from urllib.parse import urljoin


AVTRANSPORT = 'AVTransport'


def find_avtransport_control_url(root, description_url: str) -> Optional[str]:
    """在设备描述文档里找第一个 AVTransport 服务的绝对控制地址。

    不看命名空间前缀，device-1-0、device-1-1 和无命名空间的文档都能解析。
    媒体服务器、屏幕镜像、DIAL 这类设备没有 AVTransport 服务，返回 None。
    """
    def is_tag(elem, name):
        return isinstance(elem.tag, str) and (
            elem.tag == name or elem.tag.endswith('}' + name))

    def child_text(elem, name):
        return next((c.text or '' for c in elem if is_tag(c, name)), '').strip()

    for service in root.iter():
        if not is_tag(service, 'service'):
            continue
        if AVTRANSPORT in child_text(service, 'serviceType'):
            control_url = child_text(service, 'controlURL')
            if control_url:
                return urljoin(description_url, control_url)
    return None


@dataclass
class Device:
    id: str
    name: str
    device_type: str  # 'tv', 'speaker', 'box', 'unknown'
    ip: str
    port: int
    status: str  # 'online', 'busy', 'offline'
    is_default: bool = False
    manufacturer: Optional[str] = None
    model_name: Optional[str] = None
    udn: str = ""
    custom_name: Optional[str] = None  # 用户自定义名称
    # SSDP LOCATION / 实际抓到的描述地址：设备描述未必在 /description.xml
    # （TCL 电视只在根路径 "/" 提供），控制地址必须以它为基准解析
    location: str = ""
    control_url: Optional[str] = None  # AVTransport 控制地址，None 表示不能作为投屏目标

    @property
    def display_name(self) -> str:
        return self.custom_name or self.name

    def to_dict(self) -> dict:
        d = asdict(self)
        d["name"] = self.display_name
        return d
