"""Bind the kettle over Bluetooth without the Xiaomi cloud (Mi "Standard Auth" register).

Binding is what the Xiaomi Home app does once when a kettle is added: both
sides do an ECDH key exchange (P-256) and derive the 12-byte token that every
later login uses. The kettle firmware (v12, 4.1.0_0003) contains this exchange:
the P-256 constants, the HKDF labels "mible-setup-info" / "mible-login-info"
and a 20-byte "devID" record read from a 24-byte encrypted block.

Sequence (control channel 0x0010, data channel 0x0019):

    app  -> 0010  a2 00 00 00                  ask for device info
    dev  -> 0019  00 00 00 00 NN 00            device info follows, NN frames
    app  -> 0019  00 00 01 01                  ready
    dev  -> 0019  01 00 …, 02 00 …             frames: 4 header bytes + device ID
    app  -> 0019  00 00 01 00                  received
    app  -> 0010  15 00 00 00                  start key exchange
    app  -> 0019  00 00 00 03 04 00            our public key follows, 4 frames
    dev  -> 0019  00 00 01 01                  ready
    app  -> 0019  01 00 … 04 00 …              64-byte public key (x || y)
    dev  -> 0019  00 00 01 00                  received
    dev  -> 0019  00 00 00 03 04 00            its public key follows
    (ready / 4 frames / received, as above)
    app  -> 0019  00 00 00 00 02 00            encrypted device ID follows
    (ready / 2 frames / received)
    app  -> 0010  13 00 00 00                  finish
    dev  -> 0010  11 00 00 00                  bound (12 00 00 00: failed)

    secret = ECDH(our key, its key)
    E      = HKDF-SHA256(secret, salt=None, info="mible-setup-info", 64 bytes)
    token  = E[0:12], bind key = E[12:28], A = E[28:44]
    devID  = AES-CCM(A, nonce 10..1b, aad "devID", 4-byte tag) of the 20-byte ID

After binding, the old token (the one in the Xiaomi cloud) no longer works:
the Xiaomi Home app has to add the kettle again before it can use it.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
import string
import time
from dataclasses import dataclass

from bleak import BleakClient
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESCCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .const import UUID_AUTH, UUID_AUTH_INIT

_LOGGER = logging.getLogger(__name__)

CMD_GET_INFO = bytes.fromhex("a2000000")
CMD_SET_KEY = bytes.fromhex("15000000")
CMD_FINISH = bytes.fromhex("13000000")
RES_BOUND = bytes.fromhex("11000000")
RES_FAILED = bytes.fromhex("12000000")
RDY = bytes.fromhex("00000101")
OK = bytes.fromhex("00000100")
TIMEOUT = bytes.fromhex("000001050100")

TYPE_DEVICE_INFO = 0x00
TYPE_PUBLIC_KEY = 0x03
FRAME_PAYLOAD = 18
STEP_TIMEOUT = 5.0
DUP_WINDOW_S = 0.2
DID_LEN = 20


class RegisterError(Exception):
    """Binding failed. The message says at which step."""


@dataclass
class Registration:
    token: str  # 24 hex characters, what the integration logs in with
    bind_key: str  # 32 hex characters, decrypts the kettle's encrypted adverts
    did: str  # device ID written to the kettle


def _announce(kind: int, frames: int) -> bytes:
    return b"\x00\x00\x00" + bytes([kind]) + frames.to_bytes(2, "little")


def _frames(data: bytes) -> list[bytes]:
    return [
        (i // FRAME_PAYLOAD + 1).to_bytes(2, "little") + data[i : i + FRAME_PAYLOAD]
        for i in range(0, len(data), FRAME_PAYLOAD)
    ]


def _is_announce(frame: bytes) -> bool:
    return len(frame) == 6 and frame[:3] == b"\x00\x00\x00" and frame != TIMEOUT


def derive(secret: bytes) -> tuple[bytes, bytes, bytes]:
    """(token, bind key, A) from the ECDH shared secret."""
    e = HKDF(algorithm=hashes.SHA256(), length=64, salt=None, info=b"mible-setup-info").derive(
        secret
    )
    return e[0:12], e[12:28], e[28:44]


def encrypt_did(a_key: bytes, did: bytes) -> bytes:
    return AESCCM(a_key, tag_length=4).encrypt(bytes(range(0x10, 0x1C)), did, b"devID")


def new_did() -> bytes:
    """A device ID for a kettle that never had one: `blt.3.` + 13 characters, zero-padded."""
    chars = string.ascii_lowercase + string.digits
    did = b"blt.3." + "".join(secrets.choice(chars) for _ in range(13)).encode()
    return b"\x00" * (DID_LEN - len(did)) + did


def pick_did(info: bytes) -> bytes:
    """The kettle's own device ID from its info reply, or a new one if it has none."""
    did = info[4:]
    if not did.strip(b"\x00"):
        return new_did()
    return did


class _Channel:
    """Notifications from 0010 and 0019 as queues, with duplicate deliveries dropped."""

    def __init__(self, client: BleakClient) -> None:
        self._client = client
        self._queues = {UUID_AUTH_INIT: asyncio.Queue(), UUID_AUTH: asyncio.Queue()}
        self._last: dict[str, tuple[bytes, float]] = {}
        # An announcement that arrived while we waited for an acknowledgement.
        self._held: list[bytes] = []

    async def start(self) -> None:
        for uuid in self._queues:
            try:
                await self._client.stop_notify(uuid)
            except Exception:  # noqa: BLE001 - nothing to clear is fine
                pass
            await self._client.start_notify(uuid, self._on_notify)

    async def stop(self) -> None:
        for uuid in self._queues:
            try:
                await self._client.stop_notify(uuid)
            except Exception:  # noqa: BLE001
                pass

    def _on_notify(self, sender, data: bytearray) -> None:
        uuid = UUID_AUTH if str(sender.uuid).lower() == UUID_AUTH.lower() else UUID_AUTH_INIT
        frame, now = bytes(data), time.monotonic()
        last = self._last.get(uuid)
        self._last[uuid] = (frame, now)
        if last and last[0] == frame and now - last[1] < DUP_WINDOW_S:
            _LOGGER.debug("register RX %s: %s (duplicate, dropped)", uuid[4:8], frame.hex())
            return
        _LOGGER.debug("register RX %s: %s", uuid[4:8], frame.hex())
        self._queues[uuid].put_nowait(frame)

    async def _next(self, uuid: str, step: str) -> bytes:
        try:
            return await asyncio.wait_for(self._queues[uuid].get(), STEP_TIMEOUT)
        except TimeoutError as err:
            raise RegisterError(f"no reply from the kettle at step '{step}'") from err

    async def write(self, uuid: str, data: bytes) -> None:
        _LOGGER.debug("register TX %s: %s", uuid[4:8], data.hex())
        await self._client.write_gatt_char(uuid, data, response=False)

    async def read(self, uuid: str, step: str) -> bytes:
        if uuid == UUID_AUTH and self._held:
            return self._held.pop(0)
        return await self._next(uuid, step)

    async def expect(self, uuid: str, value: bytes, step: str) -> None:
        got = await self.read(uuid, step)
        if uuid == UUID_AUTH and got != value and _is_announce(got):
            # The kettle may announce its next parcel before acknowledging ours.
            self._held.append(got)
            got = await self._next(uuid, step)
        if got == TIMEOUT:
            raise RegisterError(f"the kettle timed out at step '{step}'")
        if got != value:
            raise RegisterError(f"unexpected reply {got.hex()} at step '{step}'")

    async def send_parcel(self, kind: int, data: bytes, step: str) -> None:
        frames = _frames(data)
        await self.write(UUID_AUTH, _announce(kind, len(frames)))
        await self.expect(UUID_AUTH, RDY, f"{step}: ready")
        for frame in frames:
            await self.write(UUID_AUTH, frame)
        await self.expect(UUID_AUTH, OK, f"{step}: received")

    async def recv_parcel(self, kind: int, step: str) -> bytes:
        head = await self.read(UUID_AUTH, step)
        if len(head) != 6 or head[:3] != b"\x00\x00\x00" or head[3] != kind:
            raise RegisterError(f"unexpected reply {head.hex()} at step '{step}'")
        count = int.from_bytes(head[4:6], "little")
        await self.write(UUID_AUTH, RDY)
        parts: dict[int, bytes] = {}
        while len(parts) < count:
            frame = await self.read(UUID_AUTH, f"{step}: frame {len(parts) + 1}/{count}")
            index = int.from_bytes(frame[:2], "little")
            if not 1 <= index <= count:
                raise RegisterError(f"unexpected frame {frame.hex()} at step '{step}'")
            parts[index] = frame[2:]
        await self.write(UUID_AUTH, OK)
        return b"".join(parts[i] for i in range(1, count + 1))


async def register(client: BleakClient) -> Registration:
    """Bind a connected kettle and return the new token. Needs an open connection."""
    ch = _Channel(client)
    await ch.start()
    try:
        await ch.write(UUID_AUTH_INIT, CMD_GET_INFO)
        info = await ch.recv_parcel(TYPE_DEVICE_INFO, "device info")
        did = pick_did(info)
        _LOGGER.debug("Device info %s, %d-byte device ID", info[:4].hex(), len(did))

        key = ec.generate_private_key(ec.SECP256R1())
        nums = key.public_key().public_numbers()
        our_public = nums.x.to_bytes(32, "big") + nums.y.to_bytes(32, "big")

        await ch.write(UUID_AUTH_INIT, CMD_SET_KEY)
        await ch.send_parcel(TYPE_PUBLIC_KEY, our_public, "our public key")
        their_public = await ch.recv_parcel(TYPE_PUBLIC_KEY, "kettle public key")
        if len(their_public) != 64:
            raise RegisterError(f"kettle public key has {len(their_public)} bytes, expected 64")
        try:
            peer = ec.EllipticCurvePublicKey.from_encoded_point(
                ec.SECP256R1(), b"\x04" + their_public
            )
        except ValueError as err:
            raise RegisterError("the kettle sent an invalid public key") from err

        token, bind_key, a_key = derive(key.exchange(ec.ECDH(), peer))
        await ch.send_parcel(TYPE_DEVICE_INFO, encrypt_did(a_key, did), "device ID")

        await ch.write(UUID_AUTH_INIT, CMD_FINISH)
        result = await ch.read(UUID_AUTH_INIT, "finish")
        if result == RES_FAILED:
            raise RegisterError("the kettle refused the binding")
        if result != RES_BOUND:
            raise RegisterError(f"unexpected reply {result.hex()} at step 'finish'")
        _LOGGER.info("Kettle bound without the Xiaomi cloud")
        return Registration(
            token=token.hex(),
            bind_key=bind_key.hex(),
            did=did.lstrip(b"\x00").decode(errors="replace"),
        )
    finally:
        await ch.stop()
