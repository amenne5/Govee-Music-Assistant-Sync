"""A fake Govee light on localhost, and a client wired to it."""

from __future__ import annotations

import asyncio
import json
import socket

import pytest

from govee_lights_sync import lan


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


class FakeDevice(asyncio.DatagramProtocol):
    """Records commands and answers scan and devStatus like a Govee light."""

    def __init__(self, reply_port: int) -> None:
        self.received: list[dict] = []
        self.reply_port = reply_port
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport) -> None:  # noqa: ANN001
        self.transport = transport

    def datagram_received(self, data: bytes, addr) -> None:  # noqa: ANN001
        msg = json.loads(data)["msg"]
        self.received.append(msg)
        assert self.transport is not None
        if msg["cmd"] == "scan":
            reply = {"msg": {"cmd": "scan", "data": {"ip": "127.0.0.1", "device": "AA:BB", "sku": "H61C5"}}}
            self.transport.sendto(json.dumps(reply).encode(), ("127.0.0.1", self.reply_port))
        elif msg["cmd"] == "devStatus":
            reply = {"msg": {"cmd": "devStatus", "data": {"onOff": 1, "brightness": 50}}}
            self.transport.sendto(json.dumps(reply).encode(), addr)


@pytest.fixture
async def setup():  # noqa: ANN201
    loop = asyncio.get_running_loop()
    listen, control = _free_port(), _free_port()
    device = FakeDevice(listen)
    transport, _ = await loop.create_datagram_endpoint(
        lambda: device, local_addr=("127.0.0.1", control)
    )
    client = lan.GoveeLanClient(min_interval_s=0.05)
    client._listen_port = listen  # noqa: SLF001
    client._control_port = control  # noqa: SLF001
    client._discovery_target = ("127.0.0.1", control)  # noqa: SLF001
    await client.start()
    yield client, device
    await client.close()
    transport.close()
