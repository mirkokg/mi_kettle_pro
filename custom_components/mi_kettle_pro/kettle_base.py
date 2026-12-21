"""What every kettle driver shares: decoded state, listeners and device identity.

Each protocol family has a driver (``mi_kettle_pro_ble`` for v9-v12, ``kettle_spec``
for v13-v16, ``kettle_legacy`` for v1-v7). Entities only talk to this interface and
look at ``capabilities`` to know which controls the kettle has.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from bleak import BleakClient

from .const import DEVICE_INFO_CHARS

_LOGGER = logging.getLogger(__name__)

# --- capabilities: which entities a driver can back ---
CAP_PRESETS: Final = "presets"                # five (temperature, hours) presets
CAP_PRESET_SELECT: Final = "preset_select"    # choose the active preset
CAP_WARM_AFTER_BOIL: Final = "warm_after_boil"  # keep warm after boiling on/off
CAP_MEMORY: Final = "memory"                  # remember settings after lifting
CAP_REBOIL: Final = "reboil"                  # reboil flag (v9-v12)
CAP_WARM_MODE_RAW: Final = "warm_mode_raw"    # raw warmMode byte (v9-v12)
CAP_DONE: Final = "done"                      # "done" flag
CAP_ERROR: Final = "error"                    # error code
CAP_WARM_ELAPSED: Final = "warm_elapsed"      # minutes kept warm
CAP_KEEP_WARM_TEMP: Final = "keep_warm_temp"  # single keep-warm temperature (v1-v7)
CAP_KEEP_WARM_TYPE: Final = "keep_warm_type"  # boil then cool / heat up (v1-v7)
CAP_KEEP_WARM_HOURS: Final = "keep_warm_hours"  # single keep-warm time (v1-v7)
CAP_NO_REBOIL: Final = "no_reboil"            # "do not boil again" (v1-v7)
CAP_REMOTE_BUTTONS: Final = "remote_buttons"  # Boil / Keep warm (v9-v12, patched firmware only)


@dataclass
class MiKettleStatus:
    """Decoded kettle state, the same shape for every family.

    Fields a family does not report stay None.
    """
    status_code: int | None = None
    action: str | None = None              # one of const.MI_ACTION_MAP values
    error_code: int | None = None
    error: str | None = None               # one of const.MI_ERROR_MAP values
    gear: int | None = None                # active preset 0..4
    current_temperature: int | None = None
    warm_mode: int | None = None           # keep warm after boil (raw on v9-v12)
    warm_mode_desc: str | None = None
    warm_minutes: int | None = None        # minutes kept warm so far
    reboil: bool | None = None
    memory: bool | None = None
    done: bool | None = None
    # v1-v7 single keep-warm setting
    target_temperature: int | None = None
    keep_warm_type: int | None = None      # 0 boil then cool down, 1 heat up
    keep_warm_hours: float | None = None
    no_reboil: bool | None = None


@dataclass
class MiKettlePreset:
    """One keep-warm preset."""
    index: int                # 0..4
    temperature: int          # °C
    hours: float              # keep-warm duration in hours


class KettleDevice:
    """Base for one connected kettle. Subclasses implement the protocol."""

    capabilities: frozenset[str] = frozenset()
    # Longest keep-warm time a preset accepts, in hours (0.5 h steps).
    preset_hours_max: float = 12
    # Shortest one: 1 h, except 0.5 h on v13-v16 (their app's range).
    preset_hours_min: float = 1

    def __init__(self, ble_client: BleakClient, token: str):
        self._client = ble_client
        self._token_str = token
        self._token = bytes.fromhex(token)
        self._callbacks: list[Callable[[], None]] = []

        self.is_login = False
        self.status: MiKettleStatus | None = None
        self.presets: list[MiKettlePreset] | None = None
        self.sw_version: str | None = None
        self.dev_info: dict[str, str] = {}

    @property
    def is_connected(self) -> bool:
        return self._client.is_connected

    def has(self, capability: str) -> bool:
        return capability in self.capabilities

    async def connect(self) -> None:
        raise NotImplementedError

    async def disconnect(self) -> None:
        """Drop the link; subclasses stop their notifications first."""
        self.is_login = False
        self._callbacks.clear()
        try:
            await self._client.disconnect()
        except Exception:  # noqa: BLE001
            _LOGGER.exception("BLE client cleanup failed")

    # ------------------------------------------------------------ listeners

    def register_callback(self, callback: Callable[[], None]):
        if callback not in self._callbacks:
            self._callbacks.append(callback)

    def unregister_callback(self, callback: Callable[[], None]):
        if callback in self._callbacks:
            self._callbacks.remove(callback)

    def _notify_listeners(self):
        for cb in list(self._callbacks):
            try:
                cb()
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Error in update listener")

    # ------------------------------------------------------------- identity

    async def _read_device_info(self):
        """Read whatever GAP/DIS identity characteristics the kettle serves."""
        info: dict[str, str] = {}
        for key, uuid in DEVICE_INFO_CHARS.items():
            try:
                raw = await self._client.read_gatt_char(uuid)
            except Exception:  # noqa: BLE001 - characteristic not present
                continue
            try:
                val = bytes(raw).decode("utf-8", errors="ignore").strip("\x00").strip()
            except Exception:  # noqa: BLE001
                continue
            if val:
                info[key] = val
        self.dev_info = info
        self.sw_version = info.get("sw") or info.get("fw")
        _LOGGER.debug("Device info: %s", info)

    # ------------------------------------------- controls (per capability)

    async def set_preset(self, index: int, temperature: int | None = None,
                         hours: float | None = None):
        raise NotImplementedError

    async def set_gear(self, gear: int):
        raise NotImplementedError

    async def set_warm_mode(self, warm_mode: int):
        raise NotImplementedError

    async def set_memory(self, memory: bool):
        raise NotImplementedError

    async def set_reboil(self, reboil: bool):
        raise NotImplementedError

    async def set_keep_warm(self, temperature: int | None = None,
                            keep_warm_type: int | None = None):
        raise NotImplementedError

    async def set_keep_warm_hours(self, hours: float):
        raise NotImplementedError

    async def set_no_reboil(self, no_reboil: bool):
        raise NotImplementedError

    @property
    def remote_commands(self) -> frozenset[str]:
        """Commands the running firmware understands (patched firmware only)."""
        return frozenset()

    async def press_button(self, button: str):
        raise NotImplementedError

    async def start_heat(self, target: int) -> tuple[int, int] | None:
        raise NotImplementedError

    async def finish_heat(self, restore: tuple[int, int] | None, stop: bool = True) -> bool:
        raise NotImplementedError

    async def stop_heat(self) -> bool:
        raise NotImplementedError

    @property
    def reboil(self) -> bool:
        return bool(self.status and self.status.reboil)
