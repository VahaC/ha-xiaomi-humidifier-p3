"""Fake humidifiers: one behind the client interface, one speaking miIO over UDP."""

from __future__ import annotations

import asyncio
import json
import struct
from typing import Any

from custom_components.xiaomi_humidifier_p3.device import MODEL, PROPERTIES
from custom_components.xiaomi_humidifier_p3.miio import (
    HEADER_SIZE,
    HELLO,
    MiioCommandTimeout,
    MiioDeviceError,
    MiioHandshakeError,
    MiioProtocolError,
    build_packet,
    parse_packet,
    parse_token,
)

TOKEN = "00112233445566778899aabbccddeeff"
HOST = "192.0.2.50"
MAC = "C4:93:BB:A0:10:FB"
UNIQUE_ID = "c4:93:bb:a0:10:fb"

DEFAULTS: dict[str, Any] = {
    "power": False,
    "fault": 0,
    "mode": 2,
    "target_humidity": 60,
    "humidity": 35,
    "buzzer": True,
    "child_lock": False,
    "screen": True,
    "screen_brightness": 1,
    "filter_life": 80,
    "off_delay": 0,
    "water_status": 0,
    "over_wet_protect": False,
    "fan_dry_time": 0,
}


class FakeHumidifier:
    """In-memory ``xiaomi.humidifier.p3`` with the interface of ``MiioClient``."""

    def __init__(self) -> None:
        self.model = MODEL
        self.mac = MAC
        self.values: dict[str, Any] = dict(DEFAULTS)
        self.offline = False
        self.wrong_token = False
        self.refuse: set[str] = set()
        self.fail_writes: set[str] = set()
        self.dry_after_off = 30
        self.calls: list[tuple[str, Any]] = []
        self.writes: list[tuple[str, Any]] = []
        self.filter_resets = 0
        self.closed = 0
        self.hosts: list[str] = []

    def client(self, host: str, token: str, **kwargs: Any) -> FakeHumidifier:
        """Stand-in for the ``MiioClient`` constructor."""
        parse_token(token)
        self.hosts.append(host)
        return self

    async def async_close(self) -> None:
        self.closed += 1

    async def async_send(self, method: str, params: Any = None) -> Any:
        self.calls.append((method, params))
        if self.offline:
            raise MiioHandshakeError("offline")
        if self.wrong_token:
            raise MiioCommandTimeout("wrong token")
        if method == "miIO.info":
            return {"model": self.model, "mac": self.mac, "fw_ver": "2.2.2", "hw_ver": "RTL8720C"}
        by_id = {ids: name for name, ids in PROPERTIES.items()}
        if method == "get_properties":
            out = []
            for item in params:
                name = by_id.get((item["siid"], item["piid"]))
                entry = {"did": item["did"], "siid": item["siid"], "piid": item["piid"]}
                if name is None or name in self.refuse:
                    out.append({**entry, "code": -4003})
                else:
                    out.append({**entry, "code": 0, "value": self.values[name]})
            return out
        if method == "set_properties":
            out = []
            for item in params:
                name = by_id[(item["siid"], item["piid"])]
                entry = {"did": item["did"], "siid": item["siid"], "piid": item["piid"]}
                if name in self.fail_writes:
                    raise MiioCommandTimeout(f"no answer to {name}")
                if name in self.refuse:
                    out.append({**entry, "code": -4004})
                    continue
                self.write(name, item["value"])
                out.append({**entry, "code": 0})
            return out
        if method == "action":
            if (params["siid"], params["aiid"]) == (8, 1):
                self.filter_resets += 1
                self.values["filter_life"] = 100
                return {"code": 0}
            return {"code": -4005}
        raise MiioDeviceError(-32601, "method not found")

    def write(self, name: str, value: Any) -> None:
        """Apply a write the way the device does."""
        self.writes.append((name, value))
        if name == "power":
            if value and self.values["water_status"] == 1:
                return  # an empty tank: the device stays off
            if self.values["power"] and not value:
                self.values["fan_dry_time"] = self.dry_after_off
            if value:
                self.values["fan_dry_time"] = 0
        self.values[name] = value


class FakeMiioServer(asyncio.DatagramProtocol):
    """A device speaking the real protocol on 127.0.0.1."""

    def __init__(self, token: str = TOKEN) -> None:
        self.token = parse_token(token)
        self.device_id = 0x0A0B0C0D
        self.stamp = 1000
        self.transport: asyncio.DatagramTransport | None = None
        self.port = 0
        self.drop_commands = 0
        self.silent = False
        self.requests: list[dict[str, Any]] = []
        self.hellos = 0
        self.error: dict[str, Any] | None = None
        self.result: Any = {"model": MODEL, "mac": MAC, "fw_ver": "2.2.2", "hw_ver": "RTL8720C"}

    async def start(self) -> FakeMiioServer:
        loop = asyncio.get_running_loop()
        transport, _ = await loop.create_datagram_endpoint(lambda: self, local_addr=("127.0.0.1", 0))
        self.transport = transport
        self.port = transport.get_extra_info("sockname")[1]
        return self

    def stop(self) -> None:
        if self.transport is not None:
            self.transport.close()

    def datagram_received(self, data: bytes, addr: Any) -> None:
        assert self.transport is not None
        if self.silent:
            return
        if data == HELLO:
            self.hellos += 1
            # A hello answer is the header alone; a paired device hides its token.
            reply = struct.pack(">HHIII16s", 0x2131, HEADER_SIZE, 0, self.device_id, self.stamp, b"\xff" * 16)
            self.transport.sendto(reply, addr)
            return
        try:
            _device_id, _stamp, body = parse_packet(self.token, data)
        except MiioProtocolError:
            return  # a wrong token: a real device stays silent
        request = json.loads(body)
        self.requests.append(request)
        if self.drop_commands > 0:
            self.drop_commands -= 1
            return
        answer: dict[str, Any] = {"id": request["id"]}
        if self.error is not None:
            answer["error"] = self.error
        else:
            answer["result"] = self.result
        payload = json.dumps(answer).encode()
        self.transport.sendto(build_packet(self.token, self.device_id, self.stamp, payload), addr)
