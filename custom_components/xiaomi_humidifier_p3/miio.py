"""Minimal asynchronous miIO client: local UDP, port 54321, no cloud.

No Home Assistant imports, so it is testable on its own.

Packet layout (big endian), 32-byte header followed by the encrypted payload::

    0x2131 | length | unknown (0) | device id | stamp | MD5 checksum (16 bytes)

- The hello packet is the header alone with every field after ``length`` set to 0xFF.
  The device answers with its id and its stamp (seconds since boot).
- The payload is JSON, encrypted with AES-128-CBC and PKCS#7 padding, where
  ``key = MD5(token)`` and ``iv = MD5(key + token)``.
- The checksum is ``MD5(header[0:16] + token + encrypted payload)``.

A device silently drops packets with a wrong checksum, so a wrong token looks like
"the hello is answered, the command is not". That case is reported as
:class:`MiioCommandTimeout`, a device that does not even answer the hello as
:class:`MiioHandshakeError`.
"""

from __future__ import annotations

import asyncio
import contextlib
import hashlib
import json
import logging
import random
import struct
import time
from typing import Any

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_LOGGER = logging.getLogger(__name__)

MIIO_PORT = 54321
TOKEN_HEX_LENGTH = 32

_MAGIC = 0x2131
_HEADER = struct.Struct(">HHIII16s")
HEADER_SIZE = _HEADER.size  # 32
HELLO = bytes.fromhex("21310020" + "ff" * 28)
_MAX_ID = 9999


class MiioError(Exception):
    """Base class for every error raised by this module."""


class MiioHandshakeError(MiioError):
    """The device did not answer the hello packet: it is offline or the address is wrong."""


class MiioCommandTimeout(MiioError):
    """The hello was answered but the command was not: most likely a wrong token."""


class MiioProtocolError(MiioError):
    """A packet could not be parsed."""


class MiioDeviceError(MiioError):
    """The device answered with an error object or a non-zero result code."""

    def __init__(self, code: int | None, message: str) -> None:
        """Initialize."""
        super().__init__(f"{message} (code {code})")
        self.code = code
        self.message = message


def parse_token(token: str) -> bytes:
    """Return the 16 token bytes of a 32-character hex string, or raise ``ValueError``."""
    text = token.strip()
    if len(text) != TOKEN_HEX_LENGTH:
        raise ValueError("the token must be 32 hexadecimal characters")
    return bytes.fromhex(text)


def _key_iv(token: bytes) -> tuple[bytes, bytes]:
    key = hashlib.md5(token).digest()
    return key, hashlib.md5(key + token).digest()


def encrypt(token: bytes, plaintext: bytes) -> bytes:
    """Encrypt a payload with the key and IV derived from the token."""
    key, iv = _key_iv(token)
    padder = padding.PKCS7(128).padder()
    padded = padder.update(plaintext) + padder.finalize()
    encryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).encryptor()
    return encryptor.update(padded) + encryptor.finalize()


def decrypt(token: bytes, ciphertext: bytes) -> bytes:
    """Decrypt a payload; raises :class:`MiioProtocolError` when it is not valid."""
    key, iv = _key_iv(token)
    try:
        decryptor = Cipher(algorithms.AES(key), modes.CBC(iv)).decryptor()
        padded = decryptor.update(ciphertext) + decryptor.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return unpadder.update(padded) + unpadder.finalize()
    except ValueError as err:
        raise MiioProtocolError(f"cannot decrypt the payload: {err}") from err


def build_packet(token: bytes, device_id: int, stamp: int, payload: bytes) -> bytes:
    """Build an encrypted packet carrying ``payload``."""
    encrypted = encrypt(token, payload)
    length = HEADER_SIZE + len(encrypted)
    head = _HEADER.pack(_MAGIC, length, 0, device_id, stamp & 0xFFFFFFFF, b"\x00" * 16)[:16]
    checksum = hashlib.md5(head + token + encrypted).digest()
    return head + checksum + encrypted


def parse_header(data: bytes) -> tuple[int, int, int]:
    """Return ``(length, device id, stamp)`` of a packet header."""
    if len(data) < HEADER_SIZE:
        raise MiioProtocolError(f"packet is too short: {len(data)} bytes")
    magic, length, _unknown, device_id, stamp, _checksum = _HEADER.unpack_from(data)
    if magic != _MAGIC:
        raise MiioProtocolError(f"unexpected magic 0x{magic:04x}")
    return length, device_id, stamp


def parse_packet(token: bytes, data: bytes) -> tuple[int, int, bytes]:
    """Verify and decrypt a packet. Returns ``(device id, stamp, payload)``."""
    length, device_id, stamp = parse_header(data)
    if length != len(data):
        raise MiioProtocolError(f"length field {length} does not match {len(data)} bytes")
    encrypted = data[HEADER_SIZE:]
    if not encrypted:
        return device_id, stamp, b""
    if hashlib.md5(data[:16] + token + encrypted).digest() != data[16:HEADER_SIZE]:
        raise MiioProtocolError("checksum mismatch")
    return device_id, stamp, decrypt(token, encrypted).rstrip(b"\x00")


class _Protocol(asyncio.DatagramProtocol):
    """Collects incoming datagrams in a queue."""

    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    def datagram_received(self, data: bytes, addr: Any) -> None:
        self.queue.put_nowait(data)

    def error_received(self, exc: Exception) -> None:
        _LOGGER.debug("UDP error: %s", exc)


class MiioClient:
    """One device, one request at a time."""

    def __init__(
        self,
        host: str,
        token: str,
        *,
        port: int = MIIO_PORT,
        timeout: float = 4.0,
        attempts: int = 3,
    ) -> None:
        """Initialize. ``token`` is the 32-character hex string; raises ``ValueError`` if not."""
        self.host = host
        self.port = port
        self._token = parse_token(token)
        self._timeout = timeout
        self._attempts = max(1, attempts)
        self._lock = asyncio.Lock()
        self._transport: asyncio.DatagramTransport | None = None
        self._protocol: _Protocol | None = None
        self._device_id: int | None = None
        self._stamp = 0
        self._stamp_at = 0.0
        self._id = random.randint(1, _MAX_ID - 1000)

    async def async_close(self) -> None:
        """Close the socket."""
        async with self._lock:
            self._close()

    def _close(self) -> None:
        if self._transport is not None:
            self._transport.close()
        self._transport = None
        self._protocol = None
        self._device_id = None

    async def _ensure_socket(self) -> _Protocol:
        if self._transport is None or self._transport.is_closing() or self._protocol is None:
            loop = asyncio.get_running_loop()
            self._transport, self._protocol = await loop.create_datagram_endpoint(
                _Protocol, remote_addr=(self.host, self.port)
            )
            self._device_id = None
        return self._protocol

    async def _receive(self, protocol: _Protocol, deadline: float) -> bytes | None:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            return None
        try:
            return await asyncio.wait_for(protocol.queue.get(), remaining)
        except TimeoutError:
            return None

    async def _handshake(self, protocol: _Protocol) -> bool:
        assert self._transport is not None
        self._transport.sendto(HELLO)
        deadline = time.monotonic() + self._timeout
        while (data := await self._receive(protocol, deadline)) is not None:
            try:
                length, device_id, stamp = parse_header(data)
            except MiioProtocolError:
                continue
            if length != HEADER_SIZE:
                continue  # a late answer to an earlier command
            self._device_id = device_id
            self._stamp = stamp
            self._stamp_at = time.monotonic()
            return True
        return False

    def _next_id(self, step: int = 1) -> int:
        self._id += step
        if self._id >= _MAX_ID:
            self._id = 1
        return self._id

    async def async_send(self, method: str, params: Any = None) -> Any:
        """Send one command and return its ``result``.

        Raises :class:`MiioHandshakeError`, :class:`MiioCommandTimeout` or
        :class:`MiioDeviceError`.
        """
        async with self._lock:
            return await self._send(method, [] if params is None else params)

    async def _send(self, method: str, params: Any) -> Any:
        handshake_ok = False
        for attempt in range(self._attempts):
            try:
                protocol = await self._ensure_socket()
            except OSError as err:
                raise MiioHandshakeError(f"cannot open a socket to {self.host}: {err}") from err
            while not protocol.queue.empty():
                protocol.queue.get_nowait()

            if self._device_id is None and not await self._handshake(protocol):
                continue
            handshake_ok = True
            assert self._device_id is not None and self._transport is not None

            # A device ignores an id it has already seen, so a retry jumps ahead.
            request_id = self._next_id(100 if attempt else 1)
            # Same wire format as python-miio: default JSON separators and a trailing NUL.
            payload = json.dumps({"id": request_id, "method": method, "params": params}).encode() + b"\x00"
            stamp = self._stamp + int(time.monotonic() - self._stamp_at)
            self._transport.sendto(build_packet(self._token, self._device_id, stamp, payload))

            deadline = time.monotonic() + self._timeout
            while (data := await self._receive(protocol, deadline)) is not None:
                try:
                    _device_id, _stamp, body = parse_packet(self._token, data)
                    message = json.loads(body) if body else None
                except (MiioProtocolError, ValueError) as err:
                    _LOGGER.debug("Ignoring a packet from %s: %s", self.host, err)
                    continue
                if not isinstance(message, dict) or message.get("id") != request_id:
                    continue
                if (error := message.get("error")) is not None:
                    if isinstance(error, dict):
                        raise MiioDeviceError(error.get("code"), str(error.get("message", "error")))
                    raise MiioDeviceError(None, str(error))
                return message.get("result")

            # No answer: the stamp or the id may be off, start over with a new hello.
            self._device_id = None

        with contextlib.suppress(Exception):
            self._close()
        if handshake_ok:
            raise MiioCommandTimeout(f"{self.host} answered the hello but not '{method}' (wrong token?)")
        raise MiioHandshakeError(f"no answer from {self.host}:{self.port}")
