"""Mi Smart Kettle Pro gen 2 (yunmi.kettle.v13-v16): MIoT spec properties over BLE.

Login is Xiaomi Standard Auth with the kettle's token, then every property read and
write goes AES-CCM encrypted over the FE95 service: requests on 0x001A, the kettle's
answers and pushes on 0x001B. Frame layout is in doc/models.md.

Based on the protocol work in opravdin/hass-yunmi-kettle-ble and its fork
kasiom/hass-yunmi-kettle-ble (MIT), which were captured from and tested on a real
yunmi.kettle.v14, cross-checked against the Mi Home plugin for v13-v16.
"""
from __future__ import annotations

import asyncio
import hashlib
import hmac
import logging
import os
import struct
from collections import deque

from bleak import BleakClient
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.ciphers.aead import AESCCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

from .const import DURATION_UNITS_PER_HOUR, MI_ACTION_MAP, MI_ERROR_MAP, PRESET_COUNT
from .kettle_base import (
    CAP_ERROR,
    CAP_MEMORY,
    CAP_PRESET_SELECT,
    CAP_PRESETS,
    CAP_WARM_AFTER_BOIL,
    CAP_WARM_ELAPSED,
    KettleDevice,
    MiKettlePreset,
    MiKettleStatus,
)

_LOGGER = logging.getLogger(__name__)


def _uuid(short: str) -> str:
    return f"0000{short}-0000-1000-8000-00805f9b34fb"


UUID_UPNP = _uuid("0010")      # login commands
UUID_AUTH = _uuid("0019")      # login data
UUID_SPEC_WRITE = _uuid("001a")  # app -> kettle requests (+ kettle's flow-control acks)
UUID_SPEC_NOTIFY = _uuid("001b")  # kettle -> app answers and pushes
_CHANNELS = (UUID_UPNP, UUID_AUTH, UUID_SPEC_WRITE, UUID_SPEC_NOTIFY)

CMD_PRE_LOGIN = b"\xa4"
CMD_LOGIN = bytes.fromhex("24000000")
HDR_SEND_KEY = bytes.fromhex("0000000b0100")
HDR_SEND_INFO = bytes.fromhex("0000000a0100")
RCV_RDY = bytes.fromhex("00000101")
RCV_OK = bytes.fromhex("00000100")
ACK_DATA = bytes.fromhex("00000300")
LOGIN_OK = bytes.fromhex("21000000")
LOGIN_FAILED = bytes.fromhex("23000000")
RESP_KEY = 0x0D
RESP_INFO = 0x0C

# Spec opcodes
OP_SET = 0x00
OP_SET_RESP = 0x01
OP_GET = 0x02
OP_GET_RESP = 0x03
OP_CHANGED = 0x04
OP_HELLO = 0xF0

# Value types (high nibble of the value header)
T_BOOL, T_U8, T_I8, T_U16, T_I16, T_U32, T_I32 = 0, 1, 2, 3, 4, 5, 6
_INT_FORMATS = {T_BOOL: "<B", T_U8: "<B", T_I8: "<b", T_U16: "<H", T_I16: "<h",
                T_U32: "<I", T_I32: "<i"}

# Properties (siid, piid)
P_STATUS = (2, 1)
P_ERROR = (2, 2)
# The Mi Home plugin's meaning, which differs from the published spec text:
P_WARM_AFTER_BOIL = (3, 1)  # "Automatic heat preservation after boiling", 1 = on
P_MEMORY = (3, 2)           # "Remember keep warm temperature after lifting kettle" (bool)
P_GEAR = (3, 3)            # active preset 0..4
P_WARM_TIME = (3, 5)       # seconds kept warm
P_TEMPERATURE = (3, 6)     # water temperature °C


def P_PRESET_TEMP(i: int) -> tuple[int, int]:
    return (5, 1 + i)


def P_PRESET_TIME(i: int) -> tuple[int, int]:
    return (5, 6 + i)


READ_PROPERTIES = (
    P_STATUS, P_ERROR, P_TEMPERATURE, P_WARM_AFTER_BOIL, P_MEMORY, P_GEAR, P_WARM_TIME,
    *(P_PRESET_TEMP(i) for i in range(PRESET_COUNT)),
    *(P_PRESET_TIME(i) for i in range(PRESET_COUNT)),
)
# Default value type per property when writing one never read back.
# Value types for writes, as the Mi Home plugin sends them: uint8 for everything,
# bool for the memory switch. The v14-v16 spec lists the preset durations as uint16
# minutes, but the plugin writes uint8 half-hours on every model, so writes don't
# copy the type the kettle reports on read.
_WRITE_TYPES = {P_MEMORY: T_BOOL}

# Spec status (2.1) -> the integration's action names, as the Mi Home plugin shows
# them: 1 and 2 are heating (boiling from 98 °C), 3 is keeping warm.
_ACTIONS = {
    0: "idle",
    1: "heating",
    2: "heating",
    3: "keeping_warm",
    4: "cooling_down",
    5: "sensor_fault",
}
BOILING_FROM_C = 98

_TIMEOUT = 8.0
_READ_TIMEOUT = 4.0


class SpecError(Exception):
    """Protocol error talking to a v13-v16 kettle."""


def _nonce(iv: bytes, counter: int) -> bytes:
    return iv + b"\x00\x00\x00\x00" + struct.pack("<I", counter)


def encode_value(vtype: int, value: int) -> bytes:
    fmt = _INT_FORMATS.get(vtype, "<B")
    raw = struct.pack(fmt, int(value))
    return struct.pack("<H", (vtype << 12) | len(raw)) + raw


def decode_value(header: int, raw: bytes) -> int | None:
    vtype, vlen = header >> 12, header & 0x0FFF
    raw = raw[:vlen]
    fmt = _INT_FORMATS.get(vtype)
    if fmt and len(raw) == struct.calcsize(fmt):
        return struct.unpack(fmt, raw)[0]
    if vlen in (1, 2, 4) and len(raw) == vlen:
        return int.from_bytes(raw, "little")
    return None


def build_frame(tid: int, op: int, body: bytes) -> bytes:
    """Spec frame: u16 (version 2 << 12 | total length), u16 tid, opcode, body."""
    length = 5 + len(body)
    return struct.pack("<HHB", 0x2000 | length, tid, op) + body


def parse_frame(pt: bytes) -> tuple[int, list[tuple[int, int, int, int | None]]]:
    """Decode a kettle frame into (opcode, [(siid, piid, value_type, value)]).

    get-resp entries carry a status code before the value; a non-zero status has no
    value. props-changed entries have no status.
    """
    if len(pt) < 6:
        return -1, []
    op = pt[4]
    count = pt[5]
    pos = 6
    out: list[tuple[int, int, int, int | None]] = []
    for _ in range(count):
        if op in (OP_GET_RESP, OP_SET_RESP):
            if pos + 5 > len(pt):
                break
            siid, piid, code = pt[pos], struct.unpack_from("<H", pt, pos + 1)[0], struct.unpack_from("<H", pt, pos + 3)[0]
            pos += 5
            if op == OP_SET_RESP or code != 0:
                out.append((siid, piid, -1, None))
                continue
        elif op == OP_CHANGED:
            if pos + 3 > len(pt):
                break
            siid, piid = pt[pos], struct.unpack_from("<H", pt, pos + 1)[0]
            pos += 3
        else:
            break
        if pos + 2 > len(pt):
            break
        header = struct.unpack_from("<H", pt, pos)[0]
        vlen = header & 0x0FFF
        value = decode_value(header, pt[pos + 2:pos + 2 + vlen])
        pos += 2 + vlen
        out.append((siid, piid, header >> 12, value))
    return op, out


class MiKettleSpecDevice(KettleDevice):
    """yunmi.kettle.v13-v16."""

    capabilities = frozenset({
        CAP_PRESETS, CAP_PRESET_SELECT, CAP_WARM_AFTER_BOIL, CAP_MEMORY,
        CAP_ERROR, CAP_WARM_ELAPSED,
    })
    # The v13-v16 app offers 0.5-12 h.
    preset_hours_min = 0.5

    def __init__(self, ble_client: BleakClient, token: str, model: str = "yunmi.kettle.v14"):
        super().__init__(ble_client, token)
        self._model = model
        self._inbox: deque[tuple[str, bytes]] = deque(maxlen=256)
        self._inbox_event = asyncio.Event()
        self._keys: dict[str, bytes] = {}
        self._tx_counter = -1
        self._tid = 0
        self._live = False
        self._rx_queue: asyncio.Queue[bytes] = asyncio.Queue()
        self._rx_task: asyncio.Task | None = None
        self._request_lock = asyncio.Lock()
        self._values: dict[tuple[int, int], int] = {}
        self._versions: dict[tuple[int, int], int] = {}
        self._changed = asyncio.Event()

    # ------------------------------------------------------------ lifecycle

    async def connect(self) -> None:
        for uuid in _CHANNELS:
            try:
                await self._client.stop_notify(uuid)
            except Exception:  # noqa: BLE001 - nothing to clear is fine
                pass
            await self._client.start_notify(uuid, self._on_notify)
        await self._login()
        self._live = True
        self._rx_task = asyncio.get_running_loop().create_task(self._rx_loop())
        await self._read_device_info()
        await self.refresh()

    async def disconnect(self) -> None:
        self._live = False
        self.is_login = False
        if self._rx_task:
            self._rx_task.cancel()
            try:
                await self._rx_task
            except (asyncio.CancelledError, Exception):  # noqa: BLE001
                pass
            self._rx_task = None
        for uuid in _CHANNELS:
            try:
                await self._client.stop_notify(uuid)
            except Exception:  # noqa: BLE001
                pass
        await super().disconnect()

    # --------------------------------------------------------- notification io

    def _on_notify(self, sender, data: bytearray) -> None:
        uuid = str(getattr(sender, "uuid", sender)).lower()
        payload = bytes(data)
        _LOGGER.debug("spec RX %s: %s", uuid[4:8], payload.hex())
        if self._live and uuid == UUID_SPEC_NOTIFY:
            self._rx_queue.put_nowait(payload)
            return
        self._inbox.append((uuid, payload))
        self._inbox_event.set()

    def _take(self, predicate) -> tuple[str, bytes] | None:
        for i, (uuid, data) in enumerate(self._inbox):
            if predicate(uuid, data):
                del self._inbox[i]
                return uuid, data
        return None

    async def _await(self, predicate, timeout: float = _TIMEOUT, what: str = "") -> tuple[str, bytes]:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            hit = self._take(predicate)
            if hit:
                return hit
            remaining = deadline - loop.time()
            if remaining <= 0:
                raise SpecError(f"timeout waiting for {what or 'kettle response'}")
            self._inbox_event.clear()
            try:
                await asyncio.wait_for(self._inbox_event.wait(), remaining)
            except asyncio.TimeoutError:
                pass

    async def _write(self, uuid: str, data: bytes) -> None:
        _LOGGER.debug("spec TX %s: %s", uuid[4:8], data.hex())
        await self._client.write_gatt_char(uuid, data, response=False)

    async def _write_parcels(self, uuid: str, payload: bytes) -> None:
        for i in range(0, len(payload), 18):
            await self._write(uuid, struct.pack("<H", i // 18 + 1) + payload[i:i + 18])

    async def _receive_auth(self, kind: int, length: int) -> bytes:
        """The kettle's login reply: a single direct frame ``00 00 02 <kind>`` (seen
        after the pre-login exchange) or a header ``00 00 00 <kind> <count>`` and
        numbered parcels."""
        _, frame = await self._await(
            lambda u, d: u == UUID_AUTH and len(d) >= 4 and d[:2] == b"\x00\x00"
            and d[2] in (0x00, 0x02) and d[3] == kind,
            what=f"login reply 0x{kind:02x}",
        )
        if frame[2] == 0x02:
            await self._write(UUID_AUTH, ACK_DATA)
            return frame[4:4 + length]
        count = frame[4] | (frame[5] << 8) if len(frame) >= 6 else 1
        await self._write(UUID_AUTH, RCV_RDY)
        data = b""
        for _ in range(count):
            _, part = await self._await(
                lambda u, d: u == UUID_AUTH and len(d) > 2 and d[:2] != b"\x00\x00",
                what="login parcel",
            )
            data += part[2:]
        await self._write(UUID_AUTH, RCV_OK)
        return data[:length]

    # ----------------------------------------------------------------- login

    async def _login(self) -> None:
        # The Mi Home app opens with a4; the kettle then sends 00 00 04 <n> frames
        # that the app echoes as 00 00 05 <n>. Without it the kettle never sends
        # its full state.
        await self._write(UUID_UPNP, CMD_PRE_LOGIN)
        while True:
            try:
                _, frame = await self._await(
                    lambda u, d: len(d) >= 4 and d[:3] == b"\x00\x00\x04", timeout=2.0
                )
            except SpecError:
                break
            await self._write(UUID_AUTH, b"\x00\x00\x05" + frame[3:])

        app_random = os.urandom(16)
        await self._write(UUID_UPNP, CMD_LOGIN)
        await self._write(UUID_AUTH, HDR_SEND_KEY)
        await self._await(lambda u, d: d == RCV_RDY, what="ready for app random")
        await self._write_parcels(UUID_AUTH, app_random)
        await self._await(lambda u, d: d == RCV_OK, what="app random received")

        dev_random = await self._receive_auth(RESP_KEY, 16)
        dev_info = await self._receive_auth(RESP_INFO, 32)

        salt = app_random + dev_random
        derived = HKDF(algorithm=hashes.SHA256(), length=64, salt=salt,
                       info=b"mible-login-info").derive(self._token)
        self._keys = {
            "dev_key": derived[0:16], "app_key": derived[16:32],
            "dev_iv": derived[32:36], "app_iv": derived[36:40],
        }
        expected = hmac.new(self._keys["dev_key"], dev_random + app_random, hashlib.sha256).digest()
        if not hmac.compare_digest(expected, dev_info):
            raise SpecError("the kettle rejected the token (signature mismatch); check the token")

        app_info = hmac.new(self._keys["app_key"], salt, hashlib.sha256).digest()
        await self._write(UUID_AUTH, HDR_SEND_INFO)
        await self._await(lambda u, d: d == RCV_RDY, what="ready for app signature")
        await self._write(UUID_AUTH, b"\x01\x00" + app_info)
        await self._await(lambda u, d: d == RCV_OK, what="app signature received")
        _, result = await self._await(
            lambda u, d: d in (LOGIN_OK, LOGIN_FAILED), what="login result"
        )
        if result != LOGIN_OK:
            raise SpecError("login refused by the kettle")
        self.is_login = True
        _LOGGER.info("Logged in to %s", self._model)

        # Session open: the app sends a version frame (opcode F0) and acks its echo.
        await self._send(build_frame(self._next_tid(), OP_HELLO, b""))
        try:
            await self._await(
                lambda u, d: u == UUID_SPEC_NOTIFY and d[:3] == b"\x00\x00\x02", timeout=3.0
            )
            await self._write(UUID_SPEC_NOTIFY, ACK_DATA)
        except SpecError:
            _LOGGER.debug("no reply to the session-open frame")

    # ------------------------------------------------------------ encryption

    def _next_tid(self) -> int:
        self._tid = (self._tid + 1) & 0xFFFF
        return self._tid

    def _encrypt(self, plaintext: bytes) -> bytes:
        self._tx_counter += 1
        ct = AESCCM(self._keys["app_key"], tag_length=4).encrypt(
            _nonce(self._keys["app_iv"], self._tx_counter), plaintext, None
        )
        return struct.pack("<H", self._tx_counter & 0xFFFF) + ct

    def _decrypt(self, blob: bytes) -> bytes | None:
        if len(blob) < 7:
            return None
        counter = struct.unpack_from("<H", blob)[0]
        try:
            return AESCCM(self._keys["dev_key"], tag_length=4).decrypt(
                _nonce(self._keys["dev_iv"], counter), blob[2:], None
            )
        except Exception:  # noqa: BLE001
            _LOGGER.debug("could not decrypt %s", blob.hex())
            return None

    async def _send(self, plaintext: bytes) -> None:
        """Send one encrypted request on 0x001A with the parcel handshake."""
        async with self._request_lock:
            payload = self._encrypt(plaintext)
            count = (len(payload) + 17) // 18
            await self._write(UUID_SPEC_WRITE, b"\x00\x00\x00\x00" + struct.pack("<H", count))
            await self._await(lambda u, d: d == RCV_RDY, what="ready for request")
            await self._write_parcels(UUID_SPEC_WRITE, payload)
            await self._await(lambda u, d: d == RCV_OK, what="request received")

    # ----------------------------------------------------------- receiving

    async def _rx_loop(self) -> None:
        """Handle the kettle's frames on 0x001B: answers and pushes."""
        while True:
            frame = await self._rx_queue.get()
            try:
                if frame[:3] == b"\x00\x00\x02" and len(frame) > 6:
                    await self._write(UUID_SPEC_NOTIFY, ACK_DATA)
                    self._apply(self._decrypt(frame[4:]))
                elif frame[:4] == b"\x00\x00\x00\x00" and len(frame) >= 6:
                    count = frame[4] | (frame[5] << 8)
                    await self._write(UUID_SPEC_NOTIFY, RCV_RDY)
                    blob = b""
                    for _ in range(count):
                        part = await asyncio.wait_for(self._rx_queue.get(), 3.0)
                        blob += part[2:]
                    await self._write(UUID_SPEC_NOTIFY, RCV_OK)
                    self._apply(self._decrypt(blob))
                else:
                    # Flow-control frames go to whoever is waiting for them.
                    self._inbox.append((UUID_SPEC_NOTIFY, frame))
                    self._inbox_event.set()
            except asyncio.CancelledError:
                raise
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("dropped kettle frame %s: %s", frame.hex(), err)

    def _apply(self, plaintext: bytes | None) -> None:
        if not plaintext:
            return
        op, entries = parse_frame(plaintext)
        _LOGGER.debug("spec frame op=%s %s", op, entries)
        changed = False
        for siid, piid, vtype, value in entries:
            if value is None:
                continue
            key = (siid, piid)
            self._values[key] = value
            self._versions[key] = self._versions.get(key, 0) + 1
            changed = True
        if changed:
            self._changed.set()
            self._rebuild()

    async def _wait_values(self, keys: set[tuple[int, int]], since: dict, timeout: float) -> bool:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + timeout
        while True:
            if all(self._versions.get(k, 0) > since.get(k, 0) for k in keys):
                return True
            remaining = deadline - loop.time()
            if remaining <= 0:
                return False
            self._changed.clear()
            try:
                await asyncio.wait_for(self._changed.wait(), remaining)
            except asyncio.TimeoutError:
                pass

    # ------------------------------------------------------------- reading

    async def refresh(self) -> None:
        """Read every property, one per request so each answer fits one frame
        (a large batch answer does not get through ESPHome proxies)."""
        for key in READ_PROPERTIES:
            since = {key: self._versions.get(key, 0)}
            await self._send(build_frame(self._next_tid(), OP_GET, bytes([1, key[0]]) + struct.pack("<H", key[1])))
            if not await self._wait_values({key}, since, _READ_TIMEOUT):
                _LOGGER.debug("no value for %s.%s", *key)

    def _hours(self, key: tuple[int, int]) -> float:
        # Half-hours (1..24) on every model: what the Mi Home plugin writes and a
        # real v14 reports. The v14-v16 spec's "minutes" is wrong.
        return self._values.get(key, 0) / DURATION_UNITS_PER_HOUR

    def _rebuild(self) -> None:
        v = self._values
        code = v.get(P_STATUS)
        err = v.get(P_ERROR)
        warm_s = v.get(P_WARM_TIME)
        temp = v.get(P_TEMPERATURE)
        action = _ACTIONS.get(code, "unknown") if code is not None else None
        if action == "heating" and temp is not None and temp >= BOILING_FROM_C:
            action = "boiling"
        mem = v.get(P_MEMORY)
        self.status = MiKettleStatus(
            status_code=code,
            action=action,
            error_code=err,
            error=MI_ERROR_MAP.get(err, "unknown") if err is not None else None,
            gear=v.get(P_GEAR),
            current_temperature=temp,
            warm_mode=v.get(P_WARM_AFTER_BOIL),
            memory=bool(mem) if mem is not None else None,
            warm_minutes=warm_s // 60 if warm_s is not None else None,
        )
        if all(P_PRESET_TEMP(i) in v and P_PRESET_TIME(i) in v for i in range(PRESET_COUNT)):
            self.presets = [
                MiKettlePreset(index=i, temperature=v[P_PRESET_TEMP(i)], hours=self._hours(P_PRESET_TIME(i)))
                for i in range(PRESET_COUNT)
            ]
        self._notify_listeners()

    # -------------------------------------------------------------- writing

    async def _set(self, key: tuple[int, int], value: int) -> None:
        if not self.is_login:
            raise ConnectionError("Not authenticated")
        vtype = _WRITE_TYPES.get(key, T_U8)
        body = bytes([1, key[0]]) + struct.pack("<H", key[1]) + encode_value(vtype, value)
        since = {key: self._versions.get(key, 0)}
        await self._send(build_frame(self._next_tid(), OP_SET, body))
        # The kettle confirms a write by pushing the new value back.
        if not await self._wait_values({key}, since, 3.0):
            _LOGGER.debug("kettle did not echo %s.%s=%s", key[0], key[1], value)
            return
        if self._values.get(key) != value:
            raise SpecError(f"kettle kept {key[0]}.{key[1]}={self._values.get(key)} instead of {value}")

    async def set_gear(self, gear: int):
        await self._set(P_GEAR, int(gear))

    async def set_warm_mode(self, warm_mode: int):
        await self._set(P_WARM_AFTER_BOIL, 1 if warm_mode else 0)

    async def set_memory(self, memory: bool):
        await self._set(P_MEMORY, 1 if memory else 0)

    async def set_preset(self, index: int, temperature: int | None = None,
                         hours: float | None = None):
        if not 0 <= index < PRESET_COUNT:
            raise ValueError(f"preset index out of range: {index}")
        if temperature is not None:
            await self._set(P_PRESET_TEMP(index), int(temperature))
        if hours is not None:
            raw = max(1, min(24, int(round(hours * DURATION_UNITS_PER_HOUR))))
            await self._set(P_PRESET_TIME(index), raw)
