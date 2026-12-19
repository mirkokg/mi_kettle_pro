"""Mi Kettle (yunmi.kettle.v1-v7): legacy Mi login and the AA0x characteristics.

Login is the old Mi BLE handshake: an RC4 variant keyed with the kettle's MAC and
product ID wraps the token. After that the kettle pushes its status on AA02 and
takes settings on AA01 (keep-warm type and temperature), AA04 (keep-warm time) and
AA05 (reboil).

Protocol: aprosvetova/xiaomi-kettle (reverse engineering), drndos/mikettle and
perseus177/ha-xiaomi-kettle-ble (MIT; tested on a real yunmi.kettle.v1), checked
against the Mi Home plugin for v1-v5.
"""
from __future__ import annotations

import asyncio
import logging

from bleak import BleakClient

from .const import MI_ERROR_MAP
from .kettle_base import (
    CAP_DONE,
    CAP_ERROR,
    CAP_KEEP_WARM_HOURS,
    CAP_KEEP_WARM_TEMP,
    CAP_KEEP_WARM_TYPE,
    CAP_MEMORY,
    CAP_NO_REBOIL,
    CAP_WARM_ELAPSED,
    KettleDevice,
    MiKettleStatus,
)

_LOGGER = logging.getLogger(__name__)


def _uuid(short: str) -> str:
    return f"0000{short}-0000-1000-8000-00805f9b34fb"


UUID_AUTH_INIT = _uuid("0010")
UUID_AUTH = _uuid("0001")
UUID_VERSION = _uuid("0004")
UUID_SETUP = _uuid("aa01")      # [keep-warm type, temperature] or [3, memory]
UUID_STATUS = _uuid("aa02")     # status notifications
UUID_TIME_LIMIT = _uuid("aa04")  # keep-warm time, half-hours
UUID_NO_REBOIL = _uuid("aa05")  # "do not boil again"

KEY1 = bytes([0x90, 0xCA, 0x85, 0xDE])
KEY2 = bytes([0x92, 0xAB, 0x54, 0xFA])

# AA02 byte 0 -> the integration's action names. 2 is cooling down after a boil;
# with byte 2 set it has reached the keep-warm temperature.
_ACTIONS = {0: "idle", 1: "heating", 2: "cooling_down", 3: "keeping_warm", 5: "keeping_warm"}
SETUP_MEMORY = 3                # AA01 [3, 0/1] switches "Extended warm up"

# Ranges of the Mi Home app (it never sends anything outside them).
KEEP_WARM_TEMP_MIN = 40
KEEP_WARM_TEMP_MAX = 90
KEEP_WARM_TEMP_STEP = 5
KEEP_WARM_HOURS_MIN = 1
KEEP_WARM_HOURS_MAX = 12

_AUTH_TIMEOUT = 10.0


class LegacyAuthError(Exception):
    """The kettle did not accept the login (usually a wrong token or model)."""


def reverse_mac(mac: str) -> bytes:
    return bytes(int(part, 16) for part in reversed(mac.split(":")))


def mix_a(mac: bytes, product_id: int) -> bytes:
    return bytes([mac[0], mac[2], mac[5], product_id & 0xFF, product_id & 0xFF,
                  mac[4], mac[5], mac[1]])


def mix_b(mac: bytes, product_id: int) -> bytes:
    return bytes([mac[0], mac[2], mac[5], (product_id >> 8) & 0xFF, mac[4], mac[0],
                  mac[5], product_id & 0xFF])


def cipher(key: bytes, data: bytes) -> bytes:
    """The RC4 variant of the legacy Mi login."""
    perm = bytearray(range(256))
    j = 0
    for i in range(256):
        j = (j + perm[i] + key[i % len(key)]) & 0xFF
        perm[i], perm[j] = perm[j], perm[i]
    a = b = 0
    out = bytearray()
    for byte in data:
        a = (a + 1) & 0xFF
        b = (b + perm[a]) & 0xFF
        perm[a], perm[b] = perm[b], perm[a]
        out.append(byte ^ perm[(perm[a] + perm[b]) & 0xFF])
    return bytes(out)


def parse_status(data: bytes) -> MiKettleStatus | None:
    """Decode the 12-byte AA02 notification.

    0 action, 1 mode LED (unused), 2 target reached, 3 error, 4 keep-warm temperature,
    5 water temperature, 6 keep-warm type (0 boil then cool, 1 warm up), 7-8 minutes
    kept warm, 9 do not boil again, 10 keep-warm time in half-hours, 11 memory.
    """
    if len(data) < 7:
        return None
    action = data[0]
    error = data[3]
    return MiKettleStatus(
        status_code=action,
        action=_ACTIONS.get(action, "unknown"),
        done=bool(data[2]),
        error_code=error,
        error=MI_ERROR_MAP.get(error, "unknown"),
        target_temperature=data[4],
        current_temperature=data[5],
        keep_warm_type=data[6],
        warm_minutes=int.from_bytes(data[7:9], "little") if len(data) >= 9 else None,
        no_reboil=bool(data[9]) if len(data) >= 10 else None,
        keep_warm_hours=data[10] / 2 if len(data) >= 11 else None,
        # The app shows memory on for an 11-byte packet; treat a missing byte as unknown.
        memory=bool(data[11]) if len(data) >= 12 else None,
    )


class MiKettleLegacyDevice(KettleDevice):
    """yunmi.kettle.v1-v7."""

    capabilities = frozenset({
        CAP_KEEP_WARM_TEMP, CAP_KEEP_WARM_TYPE, CAP_KEEP_WARM_HOURS, CAP_NO_REBOIL,
        CAP_MEMORY, CAP_WARM_ELAPSED, CAP_DONE, CAP_ERROR,
    })

    def __init__(self, ble_client: BleakClient, token: str, *, mac: str, product_id: int):
        super().__init__(ble_client, token)
        self._mac = reverse_mac(mac)
        self._product_id = product_id
        self._auth_queue: asyncio.Queue[bytes] = asyncio.Queue()

    async def connect(self) -> None:
        await self._login()
        await self._read_device_info()
        try:
            await self._client.stop_notify(UUID_STATUS)
        except Exception:  # noqa: BLE001
            pass
        await self._client.start_notify(UUID_STATUS, self._on_status)

    async def disconnect(self) -> None:
        self.is_login = False
        for uuid in (UUID_STATUS, UUID_AUTH):
            try:
                await self._client.stop_notify(uuid)
            except Exception:  # noqa: BLE001
                pass
        await super().disconnect()

    async def _login(self) -> None:
        await self._client.write_gatt_char(UUID_AUTH_INIT, KEY1, response=True)
        try:
            await self._client.stop_notify(UUID_AUTH)
        except Exception:  # noqa: BLE001
            pass
        await self._client.start_notify(UUID_AUTH, lambda _c, d: self._auth_queue.put_nowait(bytes(d)))
        try:
            await self._client.write_gatt_char(
                UUID_AUTH, cipher(mix_a(self._mac, self._product_id), self._token), response=True
            )
            try:
                reply = await asyncio.wait_for(self._auth_queue.get(), _AUTH_TIMEOUT)
            except asyncio.TimeoutError as err:
                raise LegacyAuthError("the kettle did not answer the login") from err
            check = cipher(mix_b(self._mac, self._product_id),
                           cipher(mix_a(self._mac, self._product_id), reply))
            if check != self._token:
                # The kettle holds another token (bound to another app or account), or
                # the model is wrong: the login mixes in the product ID. Every request
                # after this would fail with an ATT error, so stop here.
                raise LegacyAuthError(
                    "the kettle did not accept the token; check the token and the kettle model"
                )
            await self._client.write_gatt_char(UUID_AUTH, cipher(self._token, KEY2), response=True)
            # The version is only shown on the device page. The Mi Home plugins never
            # read FE95 0004, so a kettle without it must not fail the connection.
            try:
                version = await self._client.read_gatt_char(UUID_VERSION)
                self.sw_version = bytes(version).decode("ascii", "ignore").strip("\x00") or None
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug("no firmware version from FE95 0004: %s", err)
        finally:
            try:
                await self._client.stop_notify(UUID_AUTH)
            except Exception:  # noqa: BLE001
                pass
        self.is_login = True

    async def _read_device_info(self) -> None:
        version = self.sw_version
        await super()._read_device_info()
        self.sw_version = version or self.sw_version

    def _on_status(self, _sender, data: bytearray) -> None:
        status = parse_status(bytes(data))
        if status:
            self.status = status
            self._notify_listeners()

    # ---------------------------------------------------------------- writes

    def _check(self) -> None:
        if not self.is_login:
            raise ConnectionError("Not authenticated")

    async def set_keep_warm(self, temperature: int | None = None,
                            keep_warm_type: int | None = None):
        """AA01 [type, temperature]; keeps whichever part isn't given."""
        self._check()
        cur = self.status
        temp = int(temperature if temperature is not None else (cur.target_temperature if cur else 80))
        kind = int(keep_warm_type if keep_warm_type is not None else (cur.keep_warm_type if cur else 0))
        temp = max(KEEP_WARM_TEMP_MIN, min(KEEP_WARM_TEMP_MAX, temp))
        await self._client.write_gatt_char(UUID_SETUP, bytes([kind & 1, temp]), response=True)

    async def set_keep_warm_hours(self, hours: float):
        self._check()
        hours = max(KEEP_WARM_HOURS_MIN, min(KEEP_WARM_HOURS_MAX, hours))
        await self._client.write_gatt_char(UUID_TIME_LIMIT, bytes([int(round(hours * 2))]), response=True)

    async def set_no_reboil(self, no_reboil: bool):
        self._check()
        await self._client.write_gatt_char(UUID_NO_REBOIL, bytes([1 if no_reboil else 0]), response=True)

    async def set_memory(self, memory: bool):
        self._check()
        await self._client.write_gatt_char(UUID_SETUP, bytes([SETUP_MEMORY, 1 if memory else 0]), response=True)
