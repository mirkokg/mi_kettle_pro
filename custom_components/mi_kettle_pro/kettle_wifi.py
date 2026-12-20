"""Wi-Fi kettles: Smart Kettle 2 Pro (v19-v21) and Kettle 3 Pro (ym3pro).

They speak MIoT spec properties over local miIO (see miio.py). The firmware of
every model answers on the local network; only firmware updates and factory
resets are refused from there. The kettle pushes nothing locally, so the state
is polled: the changing properties every few seconds, settings less often.

Property numbers are from the firmware's own handler names (v19-v21) and the
Xiaomi Home plugins, checked against the published MIoT spec.
"""
from __future__ import annotations

import asyncio
import base64
import logging
from dataclasses import dataclass, replace
from datetime import timedelta
from typing import Any, Final

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_MAC
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CONF_DEVICE_MODEL, CONF_DEVICE_TOKEN, DOMAIN
from .miio import MiioClient, MiioError
from .models import KettleModel, get_model

_LOGGER = logging.getLogger(__name__)

POLL_INTERVAL: Final = timedelta(seconds=5)
# Settings change rarely (and only from the app or the kettle's knob).
SETTINGS_EVERY: Final = 12  # polls, about a minute

V19: Final = "yunmi.kettle.v19"
V20: Final = "xiaomi.kettle.v20"
V21: Final = "xiaomi.kettle.v21"
YM3PRO: Final = "xiaomi.kettle.ym3pro"
KETTLE_2_PRO: Final = frozenset({V19, V20, V21})
ALL: Final = frozenset({V19, V20, V21, YM3PRO})


@dataclass(frozen=True)
class Prop:
    siid: int
    piid: int
    models: frozenset[str] = ALL
    # Polled every time (state) or now and then (settings).
    fast: bool = False


# Keys are the spec names. Status values: 0 idle, 1 heating, 2 boiling,
# 3 cooling down, 4 keeping warm.
PROPS: Final[dict[str, Prop]] = {
    "status": Prop(2, 1, fast=True),
    "fault": Prop(2, 2, fast=True),
    "temperature": Prop(2, 3, fast=True),
    "target_temperature": Prop(2, 4, fast=True),
    "auto_keep_warm": Prop(2, 5, fast=True),
    "keep_warm_temperature": Prop(2, 6, fast=True),
    "on": Prop(2, 7, frozenset({V20, V21, YM3PRO}), fast=True),
    "keep_warm_time": Prop(3, 1, fast=True),
    "custom_knob_temp": Prop(3, 2, KETTLE_2_PRO),
    "lift_remember_temp": Prop(3, 4),
    "boiling_reminder": Prop(3, 5),
    "keep_warm_reminder": Prop(3, 6),
    "kettle_lifting": Prop(3, 7, fast=True),
    "extended_mode": Prop(3, 8, KETTLE_2_PRO),
    "warming_time": Prop(3, 10, fast=True),
    "target_mode": Prop(3, 11, fast=True),
    "heat_mode": Prop(3, 12),
    "boil_mode": Prop(3, 13, KETTLE_2_PRO),
    "knob_sequence": Prop(4, 1),
    **{f"knob_{n}": Prop(4, n + 1) for n in range(1, 7)},
    "scene_sequence": Prop(5, 1),
    **{f"scene_{n}": Prop(5, n + 1) for n in range(1, 6)},
    "no_disturb": Prop(6, 1),
    "extend_mode_sequence": Prop(7, 1, frozenset({YM3PRO})),
    **{f"extend_mode_{n}": Prop(7, n + 1, frozenset({YM3PRO})) for n in range(1, 7)},
}

ACTION_STOP: Final = (3, 1)
ACTION_WATER_REMINDER: Final = (5, 1)

STATUS_IDLE: Final = 0
STATUS_HEATING: Final = 1
STATUS_BOILING: Final = 2
STATUS_COOLING: Final = 3
STATUS_KEEP_WARM: Final = 4
STATUS_NAMES: Final = {
    STATUS_IDLE: "idle",
    STATUS_HEATING: "heating",
    STATUS_BOILING: "boiling",
    STATUS_COOLING: "cooling_down",
    STATUS_KEEP_WARM: "keeping_warm",
}

# target-mode (3.11) as the plugins write it. Heat is 0 on the Kettle 2 Pro and
# 3 on the Kettle 3 Pro, where 0 means standby and 2 a program started on the kettle.
MODE_BOIL: Final = 1
MODE_CUSTOM: Final = 10  # + position in the custom mode list
MAX_CUSTOM_MODES: Final = 6

BOIL_TEMPERATURE: Final = 99   # target temperature that means "boil"
HEAT_MIN: Final = 40           # the apps' range; 99 is boil
HEAT_MAX: Final = 90
WARM_MINUTES_MIN: Final = 60
WARM_MINUTES_MAX: Final = 1440
# The apps read 12 properties per request.
_BATCH: Final = 12

# Fault (2.2) is a bitmask.
FAULT_SENSOR: Final = 0x01   # E1
FAULT_HEATING: Final = 0x02  # E2

# Names the kettles ship with, stored in Chinese.
STOCK_NAMES: Final = {
    "温水": "Warm water", "泡枸杞": "Wolfberries", "花茶": "Scented tea",
    "泡奶": "Milk", "蜂蜜": "Honey", "煮茶": "Tea", "咖啡": "Coffee",
}


@dataclass(frozen=True)
class Program:
    """What the kettle does when started: heat (or boil at 99), then maybe keep warm."""

    temperature: int
    keep_warm: bool
    keep_warm_temperature: int
    keep_warm_minutes: int
    name: str = ""

    @classmethod
    def parse(cls, text: Any, default: Program, name: str = "") -> Program:
        """From "temp,keepWarm,warmTemp,warmMinutes"; the default when empty or broken."""
        try:
            temp, keep, warm, minutes = (int(x) for x in str(text).split(","))
        except (TypeError, ValueError):
            return replace(default, name=name or default.name)
        return cls(temp, bool(keep), warm, minutes, name)

    def __str__(self) -> str:
        return f"{self.temperature},{int(self.keep_warm)},{self.keep_warm_temperature},{self.keep_warm_minutes}"

    @property
    def label(self) -> str:
        """The name to show. Factory names stay stored in Chinese, as the app keeps them."""
        return STOCK_NAMES.get(self.name, self.name)

    def called(self, name: str) -> bool:
        return name in (self.name, self.label)


DEFAULT_HEAT: Final = Program(70, True, 45, 1440, "Heat")
DEFAULT_BOIL: Final = Program(BOIL_TEMPERATURE, True, 45, 1440, "Boil")


def _decode_name(name: str, b64: bool) -> str:
    if b64:
        try:
            name = base64.b64decode(name, validate=True).decode()
        except ValueError:
            pass
    return name


def _encode_name(name: str, b64: bool) -> str:
    return base64.b64encode(name.encode()).decode() if b64 else name


def validate_name(name: str) -> str:
    name = name.strip()
    if not name or "," in name or "_" in name or len(name.encode()) > 30:
        raise HomeAssistantError("A name needs 1-30 bytes and no comma or underscore")
    return name


class WifiKettleCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls one Wi-Fi kettle and sends its commands."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.entry = entry
        self.mac_address: str = entry.data[CONF_MAC]
        self.model: KettleModel = get_model(entry.data.get(CONF_DEVICE_MODEL))
        self.client = MiioClient(entry.data[CONF_HOST], entry.data[CONF_DEVICE_TOKEN])
        self.props = {k: p for k, p in PROPS.items() if self.model.model in p.models}
        self.sw_version: str | None = None
        self.wifi_rssi: int | None = None
        self.device_info_fields: dict[str, str] = {}
        # Settings are read on the first poll, then every SETTINGS_EVERY polls.
        self._polls = 0
        super().__init__(
            hass, _LOGGER, name=f"{DOMAIN}_{self.mac_address}", update_interval=POLL_INTERVAL
        )

    # The Bluetooth coordinator's interface, for the shared entity base and card.
    capabilities: frozenset[str] = frozenset()

    @property
    def kettle_3_pro(self) -> bool:
        return self.model.model == YM3PRO

    @property
    def mode_heat(self) -> int:
        return 3 if self.kettle_3_pro else 0

    @property
    def connected(self) -> bool:
        return self.last_update_success and self.data is not None

    def has(self, key: str) -> bool:
        return key in self.props

    def get(self, key: str) -> Any:
        return (self.data or {}).get(key)

    async def async_setup(self) -> None:
        # Don't fail setup when the kettle is off: entities stay unavailable until it answers.
        await self.async_refresh()

    async def async_shutdown(self) -> None:
        await super().async_shutdown()

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            full = self._polls % SETTINGS_EVERY == 0 or self.data is None
            if full:
                info = await self.client.info()
                self.sw_version = info.get("fw_ver")
                self.wifi_rssi = (info.get("ap") or {}).get("rssi")
                if info.get("hw_ver"):
                    self.device_info_fields = {"hw": str(info["hw_ver"])}
            keys = [k for k, p in self.props.items() if full or p.fast]
            values = await self._read(keys)
        except MiioError as err:
            raise UpdateFailed(str(err)) from err
        self._polls += 1
        return {**(self.data or {}), **values}

    async def _read_settings(self) -> None:
        """Read everything now, so a change made in the app isn't overwritten or missed."""
        try:
            values = await self._read(list(self.props))
        except MiioError as err:
            raise HomeAssistantError(f"Could not reach the kettle: {err}") from err
        self.async_set_updated_data({**(self.data or {}), **values})

    async def _read(self, keys: list[str]) -> dict[str, Any]:
        found: dict[str, Any] = {}
        by_id = {(self.props[k].siid, self.props[k].piid): k for k in keys}
        ids = list(by_id)
        for i in range(0, len(ids), _BATCH):
            values = await self.client.get_properties(ids[i : i + _BATCH])
            found.update({by_id[pid]: v for pid, v in values.items() if pid in by_id})
        return found

    # ------------------------------------------------------------- programs

    @property
    def heat_program(self) -> Program:
        return Program.parse(self.get("heat_mode"), DEFAULT_HEAT, "Heat")

    @property
    def boil_program(self) -> Program:
        """The Kettle 3 Pro has no boil preset: it boils with the heat preset's keep warm."""
        if self.kettle_3_pro:
            return replace(self.heat_program, temperature=BOIL_TEMPERATURE, name="Boil")
        return Program.parse(self.get("boil_mode"), DEFAULT_BOIL, "Boil")

    async def async_set_preset(self, boil: bool, **changes: Any) -> None:
        """Change the stored Heat or Boil preset; this never starts the kettle."""
        key = "boil_mode" if boil and not self.kettle_3_pro else "heat_mode"
        await self._read_settings()
        program = self.boil_program if boil else self.heat_program
        new = replace(program, **changes)
        if self.kettle_3_pro and boil:
            new = replace(new, temperature=self.heat_program.temperature)
        if new.keep_warm and new.temperature < new.keep_warm_temperature:
            raise HomeAssistantError("The keep-warm temperature can't be above the heating temperature")
        await self.async_set(key, str(new))

    @property
    def custom_modes(self) -> list[Program]:
        """The user's own modes, in the app's order."""
        if self.kettle_3_pro:
            return [m for _, m in self._ym3pro_modes()]
        modes = []
        for part in str(self.get("extended_mode") or "").split("_"):
            fields = part.split(",")
            if len(fields) == 5:
                program = Program.parse(",".join(fields[1:]), DEFAULT_HEAT, "")
                modes.append(replace(program, name=_decode_name(fields[0], False)))
        return modes

    def _ym3pro_modes(self) -> list[tuple[int, Program]]:
        """(slot, mode) in the order of extend-mode-sequence."""
        modes = []
        for slot in _sequence(self.get("extend_mode_sequence")):
            fields = str(self.get(f"extend_mode_{slot}") or "").split(",")
            if len(fields) == 5:
                program = Program.parse(",".join(fields[1:]), DEFAULT_HEAT, "")
                modes.append((slot, replace(program, name=_decode_name(fields[0], True))))
        return modes

    async def async_save_custom_mode(self, mode: Program) -> None:
        """Add a mode, or replace the one with the same name."""
        validate_name(mode.name)
        self._check_program(mode)
        await self._read_settings()
        if self.kettle_3_pro:
            await self._ym3pro_save(mode)
            return
        modes = self.custom_modes
        same = [i for i, m in enumerate(modes) if m.called(mode.name)]
        if same:
            # Keep the stored name: a factory mode keeps its Chinese name.
            modes[same[0]] = replace(mode, name=modes[same[0]].name)
        elif len(modes) >= MAX_CUSTOM_MODES:
            raise HomeAssistantError("The kettle holds 6 modes; delete one first")
        else:
            modes.append(mode)
        await self.async_set("extended_mode", _join_modes(modes))

    async def async_delete_custom_mode(self, name: str) -> None:
        await self._read_settings()
        if self.kettle_3_pro:
            modes = self._ym3pro_modes()
            slots = [slot for slot, m in modes if not m.called(name)]
            if len(slots) == len(modes):
                raise HomeAssistantError(f"No mode called {name}")
            if not slots:
                raise HomeAssistantError("The Kettle 3 Pro needs at least one mode")
            await self.async_set("extend_mode_sequence", _pad(slots, 6))
            return
        modes = self.custom_modes
        kept = [m for m in modes if not m.called(name)]
        if len(kept) == len(modes):
            raise HomeAssistantError(f"No mode called {name}")
        await self.async_set("extended_mode", _join_modes(kept))

    async def _ym3pro_save(self, mode: Program) -> None:
        modes = self._ym3pro_modes()
        for slot, existing in modes:
            if existing.called(mode.name):
                await self.async_set(f"extend_mode_{slot}", f"{_encode_name(existing.name, True)},{mode}")
                return
        text = f"{_encode_name(mode.name, True)},{mode}"
        used = [slot for slot, _ in modes]
        free = [n for n in range(1, MAX_CUSTOM_MODES + 1) if n not in used]
        if not free:
            raise HomeAssistantError("The kettle holds 6 modes; delete one first")
        # Like the app: the mode first, then the list that shows it.
        await self.async_set(f"extend_mode_{free[0]}", text)
        await self.async_set("extend_mode_sequence", _pad([*used, free[0]], 6))

    # ------------------------------------------------------------ knob presets

    @property
    def knob_presets(self) -> dict[int, Program]:
        """Slot (1-6) -> preset for the kettle's knob or keep-warm button.

        Stored as "name,boilFirst,warmTemp,warmMinutes": the kettle heats (or boils
        first) to warmTemp and holds it.
        """
        found = {}
        for slot in range(1, 7):
            fields = str(self.get(f"knob_{slot}") or "").split(",")
            if len(fields) != 4:
                continue
            try:
                boil, warm, minutes = int(fields[1]), int(fields[2]), int(fields[3])
            except ValueError:
                continue
            found[slot] = Program(
                BOIL_TEMPERATURE if boil else warm, True, warm, minutes,
                _decode_name(fields[0], self.kettle_3_pro),
            )
        return found

    async def async_set_knob_preset(
        self, slot: int, name: str, boil_first: bool, temperature: int, minutes: int
    ) -> None:
        name = validate_name(name)
        self._check_program(Program(temperature, True, temperature, minutes))
        text = f"{_encode_name(name, self.kettle_3_pro)},{int(boil_first)},{temperature},{minutes}"
        await self.async_set(f"knob_{slot}", text)

    async def async_delete_knob_preset(self, slot: int) -> None:
        await self.async_set(f"knob_{slot}", "")

    # ---------------------------------------------------------- drink reminders

    @property
    def drink_reminders(self) -> dict[int, dict[str, Any]]:
        """Slot (1-5) -> reminder. The kettle stores the times in China time (UTC+8)."""
        found = {}
        for slot in range(1, 6):
            fields = str(self.get(f"scene_{slot}") or "").split(",")
            if len(fields) != 4:
                continue
            try:
                found[slot] = {
                    "start": _from_beijing(fields[0], self.hass),
                    "end": _from_beijing(fields[1], self.hass),
                    "interval": int(fields[2]),
                    "enabled": fields[3] == "1",
                }
            except ValueError:
                continue
        return found

    async def async_set_drink_reminder(
        self, slot: int, start: str, end: str, interval: int, enabled: bool
    ) -> None:
        text = f"{_to_beijing(start, self.hass)},{_to_beijing(end, self.hass)},{interval},{int(enabled)}"
        await self.async_set(f"scene_{slot}", text)

    async def async_delete_drink_reminder(self, slot: int) -> None:
        await self.async_set(f"scene_{slot}", "")

    # --------------------------------------------------------- start and stop

    @property
    def running_mode(self) -> str | None:
        """Name of the program running now, or None when idle."""
        if self.get("status") in (None, STATUS_IDLE):
            return None
        mode = self.get("target_mode")
        boiling = self.get("target_temperature") == BOIL_TEMPERATURE
        # The Kettle 3 Pro boils in heat mode.
        if mode == (self.mode_heat if self.kettle_3_pro else MODE_BOIL) and (
            boiling or not self.kettle_3_pro
        ):
            return "Boil"
        if mode == self.mode_heat:
            return "Heat"
        if isinstance(mode, int) and mode >= MODE_CUSTOM:
            modes = self.custom_modes
            if mode - MODE_CUSTOM < len(modes):
                return modes[mode - MODE_CUSTOM].label
        return "Kettle"  # started with the kettle's own button or knob

    @property
    def mode_names(self) -> list[str]:
        return ["Boil", "Heat", *(m.label for m in self.custom_modes)]

    async def async_start(self, name: str) -> None:
        """Start a mode by name, the way the app does: one write of all its settings."""
        await self._read_settings()
        if name == "Boil":
            program = self.boil_program
            mode = self.mode_heat if self.kettle_3_pro else MODE_BOIL
            preset_key = None if self.kettle_3_pro else "boil_mode"
        elif name == "Heat":
            program, mode, preset_key = self.heat_program, self.mode_heat, "heat_mode"
        else:
            modes = self.custom_modes
            found = [i for i, m in enumerate(modes) if m.called(name)]
            if not found:
                raise HomeAssistantError(f"No mode called {name}")
            program = modes[found[0]]
            mode, preset_key = MODE_CUSTOM + found[0], None
        self._check_can_start(program)
        values: dict[str, Any] = {
            "target_temperature": program.temperature,
            "auto_keep_warm": program.keep_warm,
            "keep_warm_temperature": program.keep_warm_temperature,
            "keep_warm_time": program.keep_warm_minutes,
            "target_mode": mode,
        }
        # Like the app: the preset string only when the kettle has one.
        if preset_key and self.get(preset_key):
            values[preset_key] = str(program)
        await self.async_set_many(values)

    async def async_stop(self) -> None:
        """Stop heating or keeping warm."""
        await self.async_action(ACTION_STOP)

    def _check_can_start(self, program: Program) -> None:
        if self.get("kettle_lifting"):
            raise HomeAssistantError("The kettle is off its base")
        if self.get("fault"):
            raise HomeAssistantError("The kettle reports a fault")
        if self.get("status") in (STATUS_HEATING, STATUS_BOILING):
            raise HomeAssistantError("The kettle is already heating; stop it first")
        current = self.get("temperature")
        if not program.keep_warm and current is not None and program.temperature <= current:
            raise HomeAssistantError(
                f"The water is already {current} °C, at or above {program.temperature} °C"
            )

    @staticmethod
    def _check_program(program: Program) -> None:
        if program.temperature != BOIL_TEMPERATURE and not HEAT_MIN <= program.temperature <= HEAT_MAX:
            raise HomeAssistantError(f"Temperature must be {HEAT_MIN}-{HEAT_MAX} °C or {BOIL_TEMPERATURE} (boil)")
        if not WARM_MINUTES_MIN <= program.keep_warm_minutes <= WARM_MINUTES_MAX:
            raise HomeAssistantError("Keep-warm time must be 1-24 hours")

    # ------------------------------------------------------------- commands

    async def async_set(self, key: str, value: Any) -> None:
        """Write one property and show it right away."""
        await self.async_set_many({key: value})

    async def async_set_many(self, values: dict[str, Any]) -> None:
        """Write several properties in one request, the way the app starts a mode."""
        props = [
            {"did": "kettle", "siid": self.props[k].siid, "piid": self.props[k].piid, "value": v}
            for k, v in values.items()
        ]
        try:
            result = await self.client.send("set_properties", props)
        except MiioError as err:
            raise HomeAssistantError(f"Could not reach the kettle: {err}") from err
        failed = [r for r in result or [] if r.get("code", 0) != 0]
        if failed:
            raise HomeAssistantError(f"The kettle refused the change: {failed}")
        self.async_set_updated_data({**(self.data or {}), **values})
        await self._refresh_soon()

    async def async_action(self, action: tuple[int, int]) -> None:
        try:
            await self.client.action(*action)
        except MiioError as err:
            raise HomeAssistantError(f"Could not reach the kettle: {err}") from err
        await self._refresh_soon()

    async def _refresh_soon(self) -> None:
        # The kettle needs a moment to switch state. A direct refresh: a requested
        # one waits out the debouncer when two commands come close together.
        await asyncio.sleep(1)
        await self.async_refresh()


def _sequence(text: Any) -> list[int]:
    """Slot numbers from "1,3,0,0,0,0"; zeros are empty places."""
    slots = []
    for part in str(text or "").split(","):
        if part.strip().isdigit() and int(part) > 0:
            slots.append(int(part))
    return slots


def _pad(slots: list[int], size: int) -> str:
    return ",".join(str(n) for n in [*slots, *[0] * (size - len(slots))])


def _join_modes(modes: list[Program]) -> str:
    return "_".join(f"{m.name},{m}" for m in modes)


_BEIJING_OFFSET: Final = 8 * 60


def _local_offset(hass: HomeAssistant) -> int:
    from homeassistant.util import dt as dt_util

    offset = dt_util.now().utcoffset()
    return int(offset.total_seconds() // 60) if offset else 0


def _shift(hhmm: str, minutes: int) -> str:
    total = (int(hhmm[:2]) * 60 + int(hhmm[2:4]) + minutes) % (24 * 60)
    return f"{total // 60:02d}{total % 60:02d}"


def _from_beijing(hhmm: str, hass: HomeAssistant) -> str:
    """"0900" China time -> "HH:MM" local time."""
    if len(hhmm) != 4 or not hhmm.isdigit():
        raise ValueError(hhmm)
    local = _shift(hhmm, _local_offset(hass) - _BEIJING_OFFSET)
    return f"{local[:2]}:{local[2:]}"


def _to_beijing(hh_mm: str, hass: HomeAssistant) -> str:
    """"HH:MM" (or HH:MM:SS) local time -> "HHMM" China time."""
    parts = hh_mm.split(":")
    if len(parts) < 2 or not all(p.isdigit() for p in parts[:2]):
        raise HomeAssistantError(f"Not a time: {hh_mm}")
    return _shift(f"{int(parts[0]):02d}{int(parts[1]):02d}", _BEIJING_OFFSET - _local_offset(hass))
