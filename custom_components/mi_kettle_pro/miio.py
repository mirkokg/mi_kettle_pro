"""Xiaomi's local miIO protocol (UDP port 54321), used by the Wi-Fi kettles.

Every packet has a 32-byte header: magic 0x2131, packet length, an unknown word,
the device ID, a timestamp and an MD5 checksum. The payload is JSON, encrypted
with AES-128-CBC: key = MD5(token), IV = MD5(key + token). A "hello" packet
(header only, filled with 0xFF) returns the device ID and the device's clock,
which later packets must follow.
"""
from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import struct
import time
from typing import Any, Final

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

_LOGGER = logging.getLogger(__name__)

PORT: Final = 54321
_MAGIC: Final = 0x2131
_HELLO: Final = bytes.fromhex("21310020" + "ff" * 28)
_TIMEOUT: Final = 5.0
_RETRIES: Final = 3


class MiioError(Exception):
    """The kettle didn't answer, or answered with an error."""


def _md5(data: bytes) -> bytes:
    return hashlib.md5(data).digest()  # noqa: S324 - fixed by the protocol


class MiioCipher:
    """Encryption, decryption and packet framing for one token."""

    def __init__(self, token: bytes) -> None:
        self.token = token
        self._key = _md5(token)
        self._iv = _md5(self._key + token)

    def encrypt(self, plaintext: bytes) -> bytes:
        padder = padding.PKCS7(128).padder()
        data = padder.update(plaintext) + padder.finalize()
        enc = Cipher(algorithms.AES(self._key), modes.CBC(self._iv)).encryptor()
        return enc.update(data) + enc.finalize()

    def decrypt(self, ciphertext: bytes) -> bytes:
        dec = Cipher(algorithms.AES(self._key), modes.CBC(self._iv)).decryptor()
        data = dec.update(ciphertext) + dec.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return unpadder.update(data) + unpadder.finalize()

    def pack(self, device_id: int, stamp: int, payload: bytes) -> bytes:
        data = self.encrypt(payload)
        header = struct.pack(">HHIII", _MAGIC, 32 + len(data), 0, device_id, stamp)
        return header + _md5(header + self.token + data) + data

    def unpack(self, packet: bytes) -> tuple[int, int, bytes]:
        """(device ID, stamp, decrypted payload); the payload is empty for a hello."""
        if len(packet) < 32:
            raise MiioError("Packet too short")
        magic, length, _unknown, device_id, stamp = struct.unpack(">HHIII", packet[:16])
        if magic != _MAGIC or length != len(packet):
            raise MiioError("Not a miIO packet")
        data = packet[32:]
        if not data:
            return device_id, stamp, b""
        if _md5(packet[:16] + self.token + data) != packet[16:32]:
            raise MiioError("Wrong checksum: is the token right?")
        return device_id, stamp, self.decrypt(data)


def decode_payload(payload: bytes) -> dict[str, Any]:
    """JSON from a reply. Devices end it with NUL bytes."""
    return json.loads(payload.rstrip(b"\x00").decode("utf-8"))


class _Protocol(asyncio.DatagramProtocol):
    def __init__(self) -> None:
        self.queue: asyncio.Queue[bytes] = asyncio.Queue()

    def datagram_received(self, data: bytes, addr) -> None:
        self.queue.put_nowait(data)


class MiioClient:
    """Requests to one device. One request at a time."""

    def __init__(self, host: str, token: str, port: int = PORT) -> None:
        self.host = host
        self.port = port
        self._cipher = MiioCipher(bytes.fromhex(token))
        self._lock = asyncio.Lock()
        self._device_id = 0
        self._stamp = 0
        self._stamp_at = 0.0
        self._id = int(time.time()) % 10000

    async def _exchange(self, packet: bytes) -> bytes:
        loop = asyncio.get_running_loop()
        transport, protocol = await loop.create_datagram_endpoint(
            _Protocol, remote_addr=(self.host, self.port)
        )
        try:
            transport.sendto(packet)
            return await asyncio.wait_for(protocol.queue.get(), _TIMEOUT)
        finally:
            transport.close()

    async def _hello(self) -> None:
        device_id, stamp, _ = self._cipher.unpack(await self._exchange(_HELLO))
        self._device_id = device_id
        self._stamp = stamp
        self._stamp_at = time.monotonic()

    async def send(self, method: str, params: Any = None) -> Any:
        """Call a method and return its result."""
        async with self._lock:
            last: Exception | None = None
            for attempt in range(_RETRIES):
                try:
                    if not self._device_id or attempt:
                        await self._hello()
                    # A device drops a request ID it has already seen.
                    self._id = self._id % 9999 + 1 + (100 if attempt else 0)
                    request = {"id": self._id, "method": method, "params": [] if params is None else params}
                    stamp = self._stamp + int(time.monotonic() - self._stamp_at)
                    packet = self._cipher.pack(
                        self._device_id, stamp, json.dumps(request).encode() + b"\x00"
                    )
                    _, _, payload = self._cipher.unpack(await self._exchange(packet))
                    reply = decode_payload(payload)
                except (TimeoutError, OSError, MiioError, ValueError) as err:
                    last = err
                    continue
                if "error" in reply:
                    raise MiioError(f"{method}: {reply['error']}")
                return reply.get("result")
            raise MiioError(f"{method}: no answer from {self.host} ({last!r})")

    async def info(self) -> dict[str, Any]:
        """Model, MAC, firmware version and more."""
        return await self.send("miIO.info") or {}

    async def get_properties(self, props: list[tuple[int, int]]) -> dict[tuple[int, int], Any]:
        """MIoT properties by (siid, piid); those the device can't read are left out."""
        result = await self.send(
            "get_properties", [{"did": "kettle", "siid": s, "piid": p} for s, p in props]
        )
        values: dict[tuple[int, int], Any] = {}
        for item in result or []:
            if item.get("code") == 0 and "value" in item:
                values[(item["siid"], item["piid"])] = item["value"]
        return values

    async def set_property(self, siid: int, piid: int, value: Any) -> None:
        result = await self.send(
            "set_properties", [{"did": "kettle", "siid": siid, "piid": piid, "value": value}]
        )
        code = (result or [{}])[0].get("code", 0)
        if code != 0:
            raise MiioError(f"Setting {siid}.{piid} failed with code {code}")

    async def action(self, siid: int, aiid: int, args: list[Any] | None = None) -> None:
        result = await self.send(
            "action", {"did": "kettle", "siid": siid, "aiid": aiid, "in": args or []}
        )
        code = (result or {}).get("code", 0)
        if code != 0:
            raise MiioError(f"Action {siid}.{aiid} failed with code {code}")
