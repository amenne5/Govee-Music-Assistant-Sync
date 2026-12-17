"""Tests for the Govee LAN protocol and client against a fake UDP device."""

from __future__ import annotations

import asyncio
import base64
import json

from govee_lights_sync import lan


def test_message_encoding() -> None:
    """Message encoding."""
    assert lan.parse_message(lan.turn_message(True)) == ("turn", {"value": 1})
    assert lan.parse_message(lan.brightness_message(500)) == ("brightness", {"value": 100})
    assert lan.parse_message(lan.brightness_message(0)) == ("brightness", {"value": 1})
    cmd, data = lan.parse_message(lan.color_message(300, -5, 7))  # type: ignore[misc]
    assert cmd == "colorwc"
    assert data["color"] == {"r": 255, "g": 0, "b": 7}
    assert lan.parse_message(b"nonsense") is None


async def test_discovery(setup) -> None:
    """Discovery."""
    client, _ = setup
    devices = await client.discover(timeout=0.2)
    assert devices == [lan.GoveeDevice("127.0.0.1", "AA:BB", "H61C5")]


async def test_status_reply(setup) -> None:
    """Status reply."""
    client, _ = setup
    client.request_status("127.0.0.1")
    await asyncio.sleep(0.1)
    assert client.last_status("127.0.0.1") == {"onOff": 1, "brightness": 50}


async def test_color_updates_are_coalesced(setup) -> None:
    """Color updates are coalesced."""
    client, device = setup
    for i in range(20):
        client.set_color("127.0.0.1", i, 0, 0)
    await asyncio.sleep(0.3)
    colors = [m["data"]["color"]["r"] for m in device.received if m["cmd"] == "colorwc"]
    assert 2 <= len(colors) <= 6
    assert colors[0] == 0
    assert colors[-1] == 19  # the newest value always wins


async def test_restore_keeps_color_temperature(setup) -> None:
    """Restore keeps color temperature."""
    client, device = setup
    status = {"onOff": 0, "brightness": 40, "color": {"r": 0, "g": 0, "b": 0}, "colorTemInKelvin": 4000}
    client.restore("127.0.0.1", status)
    await asyncio.sleep(0.1)
    assert [m["cmd"] for m in device.received] == ["colorwc", "brightness", "turn"]
    assert device.received[0]["data"]["colorTemInKelvin"] == 4000


def _frame(message: dict) -> bytes:
    return base64.b64decode(message["data"]["pt"])


def test_razer_frames() -> None:
    # the mode commands as other LAN tools send them
    """Razer frames."""
    assert lan.parse_message(lan.razer_mode_message(True)) == ("razer", {"pt": "uwABsQEK"})
    assert lan.parse_message(lan.razer_mode_message(False)) == ("razer", {"pt": "uwABsQAL"})
    frame = _frame(json.loads(lan.segments_message([(1, 2, 3), (4, 5, 600)]))["msg"])
    assert frame[:-1] == bytes([0xBB, 0, 8, 0xB0, 0, 2, 1, 2, 3, 4, 5, 255])


async def test_identify_by_address(setup) -> None:
    """Identify by address."""
    client, _ = setup
    device = await client.identify("127.0.0.1", timeout=0.3, retries=1)
    assert device == lan.GoveeDevice("127.0.0.1", "AA:BB", "H61C5")


def test_parse_udp_frame_reads_a_device_reply() -> None:
    import socket
    import struct

    from govee_lights_sync.lan.client import parse_udp_frame

    body = b'{"msg":{"cmd":"scan","data":{"ip":"10.0.0.46"}}}'
    udp = struct.pack("!HHHH", 56537, 4002, 8 + len(body), 0) + body
    ip = bytes([0x45, 0, 0, 0, 0, 0, 0, 0, 64, 17, 0, 0]) + socket.inet_aton("10.0.0.46") + socket.inet_aton("10.0.0.3")
    frame = bytes(12) + b"\x08\x00" + ip + udp
    assert parse_udp_frame(frame) == (body, ("10.0.0.46", 56537))
    assert parse_udp_frame(frame[:20]) is None
    assert parse_udp_frame(bytes(12) + b"\x86\xdd" + ip + udp) is None
