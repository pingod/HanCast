"""入站渲染端的状态应答：控制点按 SCPD 读状态，空/非法值会让它放弃投屏

现场证据（2026-12-08、2026-12-19 同一台手机 16 次）：SetAVTransportURI 之后
6–15ms 就发 Stop，从未发 Play；日志里没有 ERROR/WARNING，说明它中间只问了
通用读动作（只打 DEBUG、看不到）。旧应答里 GetCurrentTransportActions 恒为空、
PlayMedium='None'（不在 allowedValueList）、NrTracks=0、TrackDuration/RelTime 为空，
严格校验的控制点会把渲染器判成不可控或没媒体。
"""
import logging
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from hancast_sidecar.protocol.dlna import DLNAProtocol

SOAP_NS = "http://schemas.xmlsoap.org/soap/envelope/"
AV_NS = "urn:schemas-upnp-org:service:AVTransport:1"
URI = "http://192.168.1.121:35179/play/2ff8040b/video.mp4"


def _call(proto, action, inner=""):
    raw = (
        f'<s:Envelope xmlns:s="{SOAP_NS}">'
        f'<s:Body><u:{action} xmlns:u="{AV_NS}">'
        f'<InstanceID>0</InstanceID>{inner}'
        f'</u:{action}></s:Body></s:Envelope>'
    ).encode("utf-8")
    res = proto.call(raw, caller_ip="192.168.1.121")
    assert b"Fault" not in res
    return res.decode("utf-8")


@pytest.fixture
def proto():
    p = DLNAProtocol()
    p.start()
    return p


def test_set_uri_publishes_media_state(proto):
    _call(proto, "SetAVTransportURI",
          f"<CurrentURI>{URI}</CurrentURI><CurrentURIMetaData></CurrentURIMetaData>")
    media = _call(proto, "GetMediaInfo")
    assert "<NrTracks>1</NrTracks>" in media
    assert "<MediaDuration>00:00:00</MediaDuration>" in media
    assert f"<CurrentURI>{URI}</CurrentURI>" in media
    assert "<PlayMedium>NETWORK</PlayMedium>" in media

    pos = _call(proto, "GetPositionInfo")
    assert "<Track>1</Track>" in pos
    assert "<TrackDuration>00:00:00</TrackDuration>" in pos
    assert "<RelTime>00:00:00</RelTime>" in pos
    assert "<AbsTime>00:00:00</AbsTime>" in pos

    assert "<PlayMedia>NETWORK</PlayMedia>" in _call(proto, "GetDeviceCapabilities")


def test_transport_actions_follow_state(proto):
    _call(proto, "SetAVTransportURI",
          f"<CurrentURI>{URI}</CurrentURI><CurrentURIMetaData></CurrentURIMetaData>")
    assert "<Actions>Play,Pause,Stop,Seek</Actions>" in _call(
        proto, "GetCurrentTransportActions")
    _call(proto, "Play", "<Speed>1</Speed>")
    assert "<Actions>Pause,Stop,Seek</Actions>" in _call(
        proto, "GetCurrentTransportActions")
    proto._last_set_uri_time -= 1  # 超过 Stop 竞态保护窗口
    _call(proto, "Stop")
    assert "<Actions>Play,Stop,Seek</Actions>" in _call(
        proto, "GetCurrentTransportActions")


def test_stop_right_after_set_uri_is_ignored(proto):
    """2026-12-20 现场：手机 SetAVTransportURI 后 6–16ms 就发 Stop，导致立刻停播重试"""
    class FakeRenderer:
        stops = 0

        def set_media_title(self, title):
            pass

        def set_media_http_headers(self, headers):
            pass

        def set_media_url(self, url, recast_source=True):
            pass

        def set_media_resume(self):
            pass

        def set_media_stop(self):
            FakeRenderer.stops += 1

    proto._renderer = FakeRenderer()
    _call(proto, "SetAVTransportURI",
          f"<CurrentURI>{URI}</CurrentURI><CurrentURIMetaData></CurrentURIMetaData>")
    _call(proto, "Stop")
    assert FakeRenderer.stops == 0
    assert "<PlayMedium>NETWORK</PlayMedium>" in _call(proto, "GetMediaInfo")
    # 另一个控制点的 Stop 不受影响
    proto.call(
        f'<s:Envelope xmlns:s="{SOAP_NS}"><s:Body>'
        f'<u:Stop xmlns:u="{AV_NS}"><InstanceID>0</InstanceID></u:Stop>'
        f'</s:Body></s:Envelope>'.encode(),
        caller_ip="192.168.1.99")
    assert FakeRenderer.stops == 1


def test_initial_states_use_allowed_values(proto):
    media = _call(proto, "GetMediaInfo")
    assert "<PlayMedium>NONE</PlayMedium>" in media
    pos = _call(proto, "GetPositionInfo")
    assert "<TrackDuration>00:00:00</TrackDuration>" in pos
    assert "<RelTime>00:00:00</RelTime>" in pos


def test_probe_actions_after_set_uri_logged_at_info(proto, caplog):
    with caplog.at_level(logging.INFO, logger="hancast.dlna"):
        _call(proto, "SetAVTransportURI",
              f"<CurrentURI>{URI}</CurrentURI><CurrentURIMetaData></CurrentURIMetaData>")
        _call(proto, "GetCurrentTransportActions")
    assert any("AVTransport_GetCurrentTransportActions" in r.message
               and "192.168.1.121" in r.message for r in caplog.records)
