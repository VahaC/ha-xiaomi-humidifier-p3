"""miIO packets and the UDP client against a fake device on 127.0.0.1."""

from __future__ import annotations

from collections.abc import AsyncGenerator
import json

import pytest

from custom_components.xiaomi_humidifier_p3.miio import (
    HEADER_SIZE,
    HELLO,
    MiioClient,
    MiioCommandTimeout,
    MiioDeviceError,
    MiioHandshakeError,
    MiioProtocolError,
    build_packet,
    decrypt,
    encrypt,
    parse_header,
    parse_packet,
    parse_token,
)

from .fakes import TOKEN, FakeMiioServer

pytestmark = pytest.mark.usefixtures("socket_enabled")

TOKEN_BYTES = bytes.fromhex(TOKEN)
PAYLOAD = {"id": 123, "method": "get_properties", "params": [{"did": "power", "siid": 2, "piid": 1}]}
# build_packet(TOKEN, 0x0A0B0C0D, 123456, json.dumps(PAYLOAD)); python-miio 0.5.12 parses it
# to the same payload, device id and stamp (cross-checked when this client was written).
REFERENCE_PACKET = bytes.fromhex(
    "21310080000000000a0b0c0d0001e2402791eee970ae273bc71111f59f170c5b"
    "1f6d3495cceacf68d15ac02f4ccb7bc75649c41bd7c969eb790d5b56276619ba"
    "f4de951310078ef5502fb8fd793802fa557657e3b7e17308c9f418ef51ed2cbb"
    "d1f5e3fa28b9a10839a85f8759e6e48f855049cdfdcb9641aa0b10ca21ab396b"
)


def test_packet_matches_the_reference_implementation() -> None:
    assert build_packet(TOKEN_BYTES, 0x0A0B0C0D, 123456, json.dumps(PAYLOAD).encode()) == REFERENCE_PACKET
    device_id, stamp, body = parse_packet(TOKEN_BYTES, REFERENCE_PACKET)
    assert (device_id, stamp) == (0x0A0B0C0D, 123456)
    assert json.loads(body) == PAYLOAD


def test_hello_packet() -> None:
    assert len(HELLO) == HEADER_SIZE
    assert HELLO[:4] == bytes.fromhex("21310020")
    assert set(HELLO[4:]) == {0xFF}


def test_encryption_round_trip() -> None:
    assert decrypt(TOKEN_BYTES, encrypt(TOKEN_BYTES, b"hello")) == b"hello"
    with pytest.raises(MiioProtocolError):
        decrypt(TOKEN_BYTES, b"\x00" * 16)


def test_wrong_token_fails_the_checksum() -> None:
    with pytest.raises(MiioProtocolError, match="checksum"):
        parse_packet(bytes(16), REFERENCE_PACKET)


def test_trailing_nul_is_stripped() -> None:
    packet = build_packet(TOKEN_BYTES, 1, 2, b'{"id":1}\x00')
    assert parse_packet(TOKEN_BYTES, packet)[2] == b'{"id":1}'


@pytest.mark.parametrize("data", [b"", b"\x21\x31", b"\x00" * HEADER_SIZE])
def test_bad_headers(data: bytes) -> None:
    with pytest.raises(MiioProtocolError):
        parse_header(data)


@pytest.mark.parametrize("token", ["", "abc", "zz112233445566778899aabbccddeeff", TOKEN + "00"])
def test_bad_tokens(token: str) -> None:
    with pytest.raises(ValueError):
        parse_token(token)


def test_token_is_trimmed() -> None:
    assert parse_token(f"  {TOKEN.upper()}\n") == TOKEN_BYTES


@pytest.fixture
async def server() -> AsyncGenerator[FakeMiioServer]:
    fake = await FakeMiioServer().start()
    yield fake
    fake.stop()


def _client(server: FakeMiioServer, token: str = TOKEN, attempts: int = 2) -> MiioClient:
    return MiioClient("127.0.0.1", token, port=server.port, timeout=0.3, attempts=attempts)


async def test_command_round_trip(server: FakeMiioServer) -> None:
    client = _client(server)
    try:
        result = await client.async_send("miIO.info")
        assert result["model"] == "xiaomi.humidifier.p3"
        assert server.requests[0]["method"] == "miIO.info"
        assert server.requests[0]["params"] == []

        # The hello is sent once; later commands reuse the device id and the stamp.
        server.result = [{"did": "power", "siid": 2, "piid": 1, "code": 0, "value": True}]
        result = await client.async_send("get_properties", [{"did": "power", "siid": 2, "piid": 1}])
        assert result[0]["value"] is True
        assert server.hellos == 1
        assert server.requests[1]["id"] == server.requests[0]["id"] + 1
    finally:
        await client.async_close()


async def test_lost_packet_is_retried_with_a_new_hello_and_id(server: FakeMiioServer) -> None:
    server.drop_commands = 1
    client = _client(server)
    try:
        assert (await client.async_send("miIO.info"))["model"] == "xiaomi.humidifier.p3"
        assert server.hellos == 2
        first, second = (request["id"] for request in server.requests)
        assert second != first
    finally:
        await client.async_close()


async def test_wrong_token_is_a_command_timeout(server: FakeMiioServer) -> None:
    client = _client(server, token="ffeeddccbbaa99887766554433221100")
    try:
        with pytest.raises(MiioCommandTimeout):
            await client.async_send("miIO.info")
        assert server.hellos == 2  # the device was there both times
        assert server.requests == []
    finally:
        await client.async_close()


async def test_silent_device_is_a_handshake_error(server: FakeMiioServer) -> None:
    server.silent = True
    client = _client(server)
    try:
        with pytest.raises(MiioHandshakeError):
            await client.async_send("miIO.info")
    finally:
        await client.async_close()


async def test_device_error_is_raised_without_a_retry(server: FakeMiioServer) -> None:
    server.error = {"code": -9999, "message": "user ack timeout"}
    client = _client(server)
    try:
        with pytest.raises(MiioDeviceError) as err:
            await client.async_send("set_properties", [])
        assert err.value.code == -9999
        assert len(server.requests) == 1
    finally:
        await client.async_close()


async def test_client_recovers_after_a_failure(server: FakeMiioServer) -> None:
    client = _client(server, attempts=1)
    try:
        server.silent = True
        with pytest.raises(MiioHandshakeError):
            await client.async_send("miIO.info")
        server.silent = False
        assert (await client.async_send("miIO.info"))["mac"]
    finally:
        await client.async_close()
