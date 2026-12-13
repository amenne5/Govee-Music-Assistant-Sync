"""
The Govee LAN API messages (UDP + JSON), and the unofficial segment streaming frames.

Discovery: multicast request to 239.255.255.250:4001, devices reply to local port 4002.
Control: unicast UDP to the device on port 4003.
"""

from __future__ import annotations

import base64
import json
from dataclasses import dataclass
from typing import Any, Final

MULTICAST_GROUP: Final = "239.255.255.250"
DISCOVERY_PORT: Final = 4001
LISTEN_PORT: Final = 4002
CONTROL_PORT: Final = 4003


@dataclass(frozen=True, slots=True)
class GoveeDevice:
    """A Govee device found on the LAN."""

    ip: str
    device_id: str
    sku: str


def build_message(cmd: str, data: dict[str, Any]) -> bytes:
    """Encode a LAN API message."""
    return json.dumps({"msg": {"cmd": cmd, "data": data}}, separators=(",", ":")).encode()


def parse_message(payload: bytes) -> tuple[str, dict[str, Any]] | None:
    """Decode a LAN API message into (cmd, data); None when it is not valid."""
    try:
        msg = json.loads(payload)["msg"]
        return str(msg["cmd"]), dict(msg.get("data") or {})
    except (ValueError, KeyError, TypeError):
        return None


def scan_message() -> bytes:
    """Return the discovery request."""
    return build_message("scan", {"account_topic": "reserve"})


def turn_message(on: bool) -> bytes:
    """Return the on/off command."""
    return build_message("turn", {"value": 1 if on else 0})


def brightness_message(percent: int) -> bytes:
    """Return the brightness command (1-100)."""
    return build_message("brightness", {"value": max(1, min(100, int(percent)))})


def color_message(red: int, green: int, blue: int) -> bytes:
    """Return the colour command; channels are 0-255."""
    color = {"r": _clamp8(red), "g": _clamp8(green), "b": _clamp8(blue)}
    return build_message("colorwc", {"color": color, "colorTemInKelvin": 0})


def razer_mode_message(on: bool) -> bytes:
    """Return the command that enters or leaves segment streaming."""
    return _razer_message(0xB1, [int(on)])


def segments_message(colors: list[tuple[int, int, int]]) -> bytes:
    """Return one segment streaming frame, one colour per segment from the start of the light."""
    channels = [_clamp8(value) for color in colors for value in color]
    return _razer_message(0xB0, [0, len(colors), *channels])


def _razer_message(command: int, payload: list[int]) -> bytes:
    """
    Wrap a frame of Govee's "razer" streaming protocol.

    Not part of the documented LAN API. The frame is 0xBB, a 2-byte payload length, the
    command, the payload and an XOR checksum, sent base64 encoded.
    """
    frame = [0xBB, len(payload) >> 8, len(payload) & 0xFF, command, *payload]
    checksum = 0
    for byte in frame:
        checksum ^= byte
    return build_message("razer", {"pt": base64.b64encode(bytes([*frame, checksum])).decode()})


def status_message() -> bytes:
    """Return the status query."""
    return build_message("devStatus", {})


def _clamp8(value: int) -> int:
    return max(0, min(255, int(value)))
