"""Async client for the Govee LAN API: discovery, control and rate-limited colour updates."""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import logging
import socket
import struct
import time
from collections.abc import AsyncIterator
from typing import Any, Final

from .protocol import (
    CONTROL_PORT,
    DISCOVERY_PORT,
    LISTEN_PORT,
    MULTICAST_GROUP,
    GoveeDevice,
    brightness_message,
    build_message,
    color_message,
    parse_message,
    razer_mode_message,
    scan_message,
    segments_message,
    status_message,
    turn_message,
)

LOGGER = logging.getLogger(__name__)

# Fewest seconds between colour commands per device. Govee does not document a limit; this is a
# conservative default that the "Update rate" setting overrides.
DEFAULT_MIN_INTERVAL_S: Final = 0.1


_ETH_HEADER: Final = 14
_ETH_P_IP: Final = 0x0800
_SO_ATTACH_FILTER: Final = getattr(socket, "SO_ATTACH_FILTER", 26)

# Classic BPF: IPv4, UDP, not a fragment, destination port 4002. Everything else is dropped in
# the kernel, so the listener below sees only the devices' replies.
_REPLY_FILTER: Final = (
    (0x28, 0, 0, 12),  # ldh [12]            ethertype
    (0x15, 0, 8, _ETH_P_IP),  # jeq IPv4 else drop
    (0x30, 0, 0, 23),  # ldb [23]            IP protocol
    (0x15, 0, 6, 17),  # jeq UDP else drop
    (0x28, 0, 0, 20),  # ldh [20]            flags and fragment offset
    (0x45, 4, 0, 0x1FFF),  # jset fragment else drop
    (0xB1, 0, 0, _ETH_HEADER),  # ldx 4*([14]&0xf)   IP header length
    (0x48, 0, 0, 16),  # ldh [x+16]          UDP destination port
    (0x15, 0, 1, LISTEN_PORT),  # jeq 4002 else drop
    (0x06, 0, 0, 262144),  # accept
    (0x06, 0, 0, 0),  # drop
)


class _SockFilter(ctypes.Structure):
    _fields_ = (("code", ctypes.c_ushort), ("jt", ctypes.c_ubyte), ("jf", ctypes.c_ubyte), ("k", ctypes.c_uint))


class _SockFprog(ctypes.Structure):
    _fields_ = (("len", ctypes.c_ushort), ("filter", ctypes.POINTER(_SockFilter)))


def parse_udp_frame(frame: bytes) -> tuple[bytes, tuple[str, int]] | None:
    """Return (payload, (source ip, source port)) of an Ethernet frame holding a UDP packet."""
    if len(frame) < _ETH_HEADER + 28 or frame[12:14] != b"\x08\x00" or frame[_ETH_HEADER + 9] != 17:
        return None
    start = _ETH_HEADER + (frame[_ETH_HEADER] & 0x0F) * 4
    if len(frame) < start + 8:
        return None
    source_port, _, length = struct.unpack("!HHH", frame[start : start + 6])
    payload = frame[start + 8 : start + length]
    return payload, (socket.inet_ntoa(frame[_ETH_HEADER + 12 : _ETH_HEADER + 16]), source_port)


class _Endpoint(asyncio.DatagramProtocol):
    def __init__(self, client: GoveeLanClient) -> None:
        self._client = client

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        self._client._on_datagram(data, addr)


class GoveeLanClient:
    """Discovers Govee devices and sends them commands, with per-device rate limiting."""

    def __init__(self, min_interval_s: float = DEFAULT_MIN_INTERVAL_S) -> None:
        """Initialize the client; no sockets are opened until :meth:`start`."""
        self._min_interval_s = min_interval_s
        self._transport: asyncio.DatagramTransport | None = None
        self._sniffer: socket.socket | None = None
        self._found: dict[str, GoveeDevice] = {}
        self._status: dict[str, dict[str, Any]] = {}
        self._last_sent: dict[str, float] = {}
        self._pending_color: dict[str, bytes] = {}
        self._flush_handles: dict[str, asyncio.TimerHandle] = {}
        # test hooks
        self._listen_port = LISTEN_PORT
        self._control_port = CONTROL_PORT
        self._discovery_target = (MULTICAST_GROUP, DISCOVERY_PORT)

    def set_min_interval(self, seconds: float) -> None:
        """Change the fewest seconds between colour commands per device."""
        self._min_interval_s = seconds

    async def start(self) -> None:
        """Open the UDP socket that listens for device replies."""
        if self._transport is not None:
            return
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", self._listen_port))
            group = struct.pack("4sl", socket.inet_aton(MULTICAST_GROUP), socket.INADDR_ANY)
            try:
                sock.setsockopt(socket.IPPROTO_IP, socket.IP_ADD_MEMBERSHIP, group)
            except OSError:
                LOGGER.debug("Could not join multicast group; unicast replies still work")
            sock.setblocking(False)
            loop = asyncio.get_running_loop()
            transport, _ = await loop.create_datagram_endpoint(lambda: _Endpoint(self), sock=sock)
        except OSError:
            sock.close()
            raise
        self._transport = transport
        self._start_sniffer()

    def _start_sniffer(self) -> None:
        """
        Also read the devices' replies straight off the network interface.

        Devices always answer to port 4002 of this host. When another program (Home Assistant's
        Govee integration) holds that port on this host's own address, it takes every reply and a
        socket of ours never sees one. A packet socket sees them all, and a kernel filter keeps
        it to those replies. It needs the network-raw permission; without it, this is skipped.
        """
        if self._sniffer is not None or self._listen_port != LISTEN_PORT:
            return
        try:
            sniffer = socket.socket(socket.AF_PACKET, socket.SOCK_RAW, socket.htons(_ETH_P_IP))
        except (AttributeError, OSError) as err:
            LOGGER.debug("Cannot listen on the network interface for replies: %s", err)
            return
        try:
            filters = (_SockFilter * len(_REPLY_FILTER))(*_REPLY_FILTER)
            program = _SockFprog(len(_REPLY_FILTER), filters)
            sniffer.setsockopt(socket.SOL_SOCKET, _SO_ATTACH_FILTER, bytes(program))
            sniffer.setblocking(False)
            asyncio.get_running_loop().add_reader(sniffer.fileno(), self._read_sniffer, sniffer)
        except OSError as err:
            LOGGER.debug("Cannot filter the network interface for replies: %s", err)
            sniffer.close()
            return
        self._sniffer = sniffer

    def _read_sniffer(self, sniffer: socket.socket) -> None:
        while True:
            try:
                frame = sniffer.recv(65535)
            except (BlockingIOError, InterruptedError):
                return
            except OSError:
                return
            if (parsed := parse_udp_frame(frame)) is not None:
                self._on_datagram(*parsed)

    async def close(self) -> None:
        """Close the socket and drop pending sends."""
        for handle in self._flush_handles.values():
            handle.cancel()
        self._flush_handles.clear()
        self._pending_color.clear()
        if self._sniffer is not None:
            with contextlib.suppress(Exception):
                asyncio.get_running_loop().remove_reader(self._sniffer.fileno())
            self._sniffer.close()
            self._sniffer = None
        if self._transport is not None:
            self._transport.close()
            self._transport = None

    async def discover(self, timeout: float = 2.0) -> list[GoveeDevice]:
        """Send a scan request and collect replies for ``timeout`` seconds."""
        if self._transport is None:
            await self.start()
        assert self._transport is not None
        async with self._receiving(self._discovery_target):
            self._transport.sendto(scan_message(), self._discovery_target)
            await asyncio.sleep(timeout)
        return list(self._found.values())

    async def identify(self, ip: str, timeout: float = 1.0, retries: int = 3) -> GoveeDevice | None:
        """Ask one known address who it is (unicast scan); None when it never answers."""
        if self._transport is None:
            await self.start()
        assert self._transport is not None
        target = (ip, self._discovery_target[1])
        async with self._receiving(target):
            for _ in range(retries):
                self._transport.sendto(scan_message(), target)
                deadline = time.monotonic() + timeout
                while ip not in self._found and time.monotonic() < deadline:
                    await asyncio.sleep(0.02)
                if ip in self._found:
                    break
        return self._found.get(ip)

    async def query_status(self, ip: str, timeout: float = 0.6) -> dict[str, Any] | None:
        """Ask a device for its status and wait for the reply; None when none arrives."""
        if self._transport is None:
            return None
        self._status.pop(ip, None)
        async with self._receiving((ip, self._control_port)):
            self.request_status(ip)
            deadline = time.monotonic() + timeout
            while ip not in self._status and time.monotonic() < deadline:
                await asyncio.sleep(0.02)
        return self._status.get(ip)

    @contextlib.asynccontextmanager
    async def _receiving(self, remote: tuple[str, int]) -> AsyncIterator[None]:
        """
        Claim replies on this host's own address for a moment.

        Devices always reply to port 4002. Another program bound to that port on a specific
        address (Home Assistant's Govee integration) takes every reply from our wildcard
        socket, so bind the same address briefly and give it back right after.
        """
        transport: asyncio.BaseTransport | None = None
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
                probe.connect(remote)  # sends nothing; only picks the outgoing interface
                local_ip = probe.getsockname()[0]
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            try:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((local_ip, self._listen_port))
                sock.setblocking(False)
                loop = asyncio.get_running_loop()
                transport, _ = await loop.create_datagram_endpoint(
                    lambda: _Endpoint(self), sock=sock
                )
            except OSError:
                sock.close()
                raise
        except OSError as err:
            LOGGER.debug("Cannot claim port %s: %s", self._listen_port, err)
        try:
            yield
        finally:
            if transport is not None:
                transport.close()

    def known_devices(self) -> list[GoveeDevice]:
        """Return the devices seen so far."""
        return list(self._found.values())

    def last_status(self, ip: str) -> dict[str, Any] | None:
        """Return the last devStatus reply of a device, if any."""
        return self._status.get(ip)

    def _send(self, ip: str, payload: bytes) -> None:
        if self._transport is None:
            return
        self._transport.sendto(payload, (ip, self._control_port))
        self._last_sent[ip] = time.monotonic()

    def turn(self, ip: str, on: bool) -> None:
        """Turn a device on or off."""
        self._send(ip, turn_message(on))

    def set_brightness(self, ip: str, percent: int) -> None:
        """Set a device's brightness (1-100)."""
        self._send(ip, brightness_message(percent))

    def request_status(self, ip: str) -> None:
        """Ask a device for its status; the reply lands in :meth:`last_status`."""
        self._send(ip, status_message())

    def set_segment_mode(self, ip: str, on: bool) -> None:
        """Enter or leave segment streaming. Frames are ignored outside it."""
        if not on:
            self._drop_pending(ip)
        self._send(ip, razer_mode_message(on))

    def set_segments(self, ip: str, colors: list[tuple[int, int, int]]) -> None:
        """Set every segment's colour; rate limited like :meth:`set_color`."""
        self._queue(ip, segments_message(colors))

    def set_color(self, ip: str, red: int, green: int, blue: int) -> None:
        """
        Set a device's colour without blocking, newest value wins.

        Calls faster than the minimum interval are coalesced: only the latest colour is sent
        once the interval has passed, so a 30 Hz render loop cannot flood the device.
        """
        self._queue(ip, color_message(red, green, blue))

    def _queue(self, ip: str, payload: bytes) -> None:
        if self._transport is None:
            return
        wait = self._last_sent.get(ip, 0.0) + self._min_interval_s - time.monotonic()
        if wait <= 0 and ip not in self._flush_handles:
            self._send(ip, payload)
            return
        self._pending_color[ip] = payload
        if ip not in self._flush_handles:
            loop = asyncio.get_running_loop()
            self._flush_handles[ip] = loop.call_later(max(wait, 0.0), self._flush, ip)

    def restore(self, ip: str, status: dict[str, Any]) -> None:
        """Put a device back the way a devStatus reply described it, all at once."""
        self._drop_pending(ip)
        for payload in self.restore_messages(status):
            self._send(ip, payload)

    @staticmethod
    def restore_messages(status: dict[str, Any]) -> list[bytes]:
        """Return the commands that put a device back the way a devStatus reply described it."""
        messages: list[bytes] = []
        color = status.get("color")
        if isinstance(color, dict):
            data = {"color": color, "colorTemInKelvin": status.get("colorTemInKelvin", 0)}
            messages.append(build_message("colorwc", data))
        brightness = status.get("brightness")
        if isinstance(brightness, int | float) and not isinstance(brightness, bool):
            messages.append(brightness_message(max(0, min(100, int(brightness)))))
        if status.get("onOff") == 0:
            messages.append(turn_message(False))
        return messages

    def send(self, ip: str, payload: bytes) -> None:
        """Send one command straight away, skipping the rate limit."""
        self._send(ip, payload)

    def _drop_pending(self, ip: str) -> None:
        if handle := self._flush_handles.pop(ip, None):
            handle.cancel()
        self._pending_color.pop(ip, None)

    def _flush(self, ip: str) -> None:
        self._flush_handles.pop(ip, None)
        payload = self._pending_color.pop(ip, None)
        if payload is not None:
            self._send(ip, payload)

    def _on_datagram(self, data: bytes, addr: tuple[str, int]) -> None:
        parsed = parse_message(data)
        if parsed is None:
            return
        cmd, body = parsed
        if cmd == "scan" and "ip" in body:
            device = GoveeDevice(
                ip=str(body["ip"]),
                device_id=str(body.get("device", "")),
                sku=str(body.get("sku", "")),
            )
            self._found[device.ip] = device
        elif cmd == "devStatus":
            self._status[addr[0]] = body
