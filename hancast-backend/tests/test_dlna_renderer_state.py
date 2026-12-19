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
    _call(proto, "Stop")
    assert "<Actions>Play,Stop,Seek</Actions>" in _call(
        proto, "GetCurrentTransportActions")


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
