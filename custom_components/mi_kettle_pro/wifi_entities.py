"""Entities of the Wi-Fi kettles (see kettle_wifi.py).

Each platform module asks for its Wi-Fi entities here when the entry is a Wi-Fi
kettle. Settings entities only change what the kettle stores (presets, modes,
switches); only the buttons and the mode select start or stop it.
"""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.components.button import ButtonEntity
from homeassistant.components.event import EventEntity
from homeassistant.components.number import NumberDeviceClass, NumberEntity, NumberMode
from homeassistant.components.select import SelectEntity
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.components.switch import SwitchEntity
from homeassistant.const import (
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import callback
from homeassistant.exceptions import ServiceValidationError

from .entity import MiKettleProEntity
from .kettle_wifi import (
    BOIL_TEMPERATURE,
    FAULT_HEATING,
    FAULT_SENSOR,
    HEAT_MAX,
    HEAT_MIN,
    STATUS_BOILING,
    STATUS_COOLING,
    STATUS_HEATING,
    STATUS_IDLE,
    STATUS_KEEP_WARM,
    STATUS_NAMES,
    WifiKettleCoordinator,
)

FAULT_NONE = "none"
MODE_OFF = "Off"


class _WifiEntity(MiKettleProEntity):
    coordinator: WifiKettleCoordinator
    _key: str

    def __init__(self, coordinator: WifiKettleCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{self._mac}_{key}"
        self._attr_translation_key = key


# ------------------------------------------------------------------ sensors


def sensors(c: WifiKettleCoordinator) -> list[SensorEntity]:
    entities: list[SensorEntity] = [
        StatusSensor(c, "status"),
        TemperatureSensor(c, "current_temperature", "temperature"),
        TemperatureSensor(c, "target_temperature", "target_temperature"),
        FaultSensor(c, "error"),
        ProgramSensor(c, "program"),
        WarmingTimeSensor(c, "warming_time"),
        KnobPresetsSensor(c, "knob_presets"),
        DrinkRemindersSensor(c, "drink_reminders"),
        FirmwareSensor(c, "firmware_version"),
        SignalSensor(c, "signal_strength"),
    ]
    return entities


class StatusSensor(_WifiEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = list(STATUS_NAMES.values())
    _attr_icon = "mdi:kettle"

    @property
    def native_value(self) -> str | None:
        return STATUS_NAMES.get(self.coordinator.get("status"))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        return {
            "lifted": c.get("kettle_lifting"),
            "auto_keep_warm": c.get("auto_keep_warm"),
            "keep_warm_temperature": c.get("keep_warm_temperature"),
            "keep_warm_minutes": c.get("keep_warm_time"),
            "program": c.running_mode,
        }


class TemperatureSensor(_WifiEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, c: WifiKettleCoordinator, key: str, prop: str) -> None:
        super().__init__(c, key)
        self._prop = prop

    @property
    def native_value(self) -> int | None:
        return self.coordinator.get(self._prop)


class FaultSensor(_WifiEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = [FAULT_NONE, "sensor", "heating"]
    _attr_icon = "mdi:alert-circle-outline"

    @property
    def native_value(self) -> str | None:
        fault = self.coordinator.get("fault")
        if fault is None:
            return None
        if fault & FAULT_SENSOR:
            return "sensor"
        if fault & FAULT_HEATING:
            return "heating"
        return FAULT_NONE if fault == 0 else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"raw_code": self.coordinator.get("fault")}


class ProgramSensor(_WifiEntity, SensorEntity):
    """The running program: Boil, Heat, a custom mode, or Kettle (started on the kettle)."""

    _attr_icon = "mdi:playlist-play"

    @property
    def native_value(self) -> str:
        return self.coordinator.running_mode or MODE_OFF


class WarmingTimeSensor(_WifiEntity, SensorEntity):
    """warming-time (3.10), 0-720 min; the apps read it but never show it."""

    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> int | None:
        return self.coordinator.get("warming_time")


class KnobPresetsSensor(_WifiEntity, SensorEntity):
    """How many knob presets are stored; the presets are in the attributes."""

    _attr_icon = "mdi:knob"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> int:
        return len(self.coordinator.knob_presets)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "presets": [
                {
                    "slot": slot,
                    "name": p.label,
                    "boil_first": p.temperature != p.keep_warm_temperature,
                    "temperature": p.keep_warm_temperature,
                    "hours": p.keep_warm_minutes / 60,
                }
                for slot, p in self.coordinator.knob_presets.items()
            ],
            "temperature_modes": self.coordinator.get("custom_knob_temp"),
        }


class DrinkRemindersSensor(_WifiEntity, SensorEntity):
    """How many drink reminders are on; all of them are in the attributes."""

    _attr_icon = "mdi:cup-water"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def native_value(self) -> int:
        return sum(r["enabled"] for r in self.coordinator.drink_reminders.values())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "reminders": [
                {"slot": slot, **r} for slot, r in self.coordinator.drink_reminders.items()
            ]
        }


class FirmwareSensor(_WifiEntity, SensorEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:chip"

    @property
    def native_value(self) -> str | None:
        return self.coordinator.sw_version


class SignalSensor(_WifiEntity, SensorEntity):
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def native_value(self) -> int | None:
        return self.coordinator.wifi_rssi


# ----------------------------------------------------------- binary sensors


def binary_sensors(c: WifiKettleCoordinator) -> list[BinarySensorEntity]:
    return [LiftedSensor(c, "lifted")]


class LiftedSensor(_WifiEntity, BinarySensorEntity):
    _attr_icon = "mdi:kettle-off-outline"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.get("kettle_lifting")


# ------------------------------------------------------------------ numbers


def numbers(c: WifiKettleCoordinator) -> list[NumberEntity]:
    entities: list[NumberEntity] = [
        PresetNumber(c, "heat_temperature", False, "temperature"),
        PresetNumber(c, "heat_keep_warm_temperature", False, "keep_warm_temperature"),
        PresetNumber(c, "heat_keep_warm_hours", False, "keep_warm_minutes"),
    ]
    if not c.kettle_3_pro:
        entities += [
            PresetNumber(c, "boil_keep_warm_temperature", True, "keep_warm_temperature"),
            PresetNumber(c, "boil_keep_warm_hours", True, "keep_warm_minutes"),
        ]
    return entities


class PresetNumber(_WifiEntity, NumberEntity):
    """One value of the stored Heat or Boil preset. Changing it doesn't start the kettle."""

    _attr_mode = NumberMode.SLIDER
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, c: WifiKettleCoordinator, key: str, boil: bool, field: str) -> None:
        super().__init__(c, key)
        self._boil = boil
        self._field = field
        if field == "keep_warm_minutes":
            self._attr_native_min_value, self._attr_native_max_value = 1, 24
            self._attr_native_step = 0.5
            self._attr_native_unit_of_measurement = UnitOfTime.HOURS
            self._attr_icon = "mdi:timer-outline"
        else:
            # Kettle 3 Pro: like its app, Heat's temperature goes on to "Boil" (99 °C);
            # it has no separate boil preset.
            boil_stop = c.kettle_3_pro and key == "heat_temperature"
            self._attr_native_min_value = HEAT_MIN
            self._attr_native_max_value = BOIL_TEMPERATURE if boil_stop else HEAT_MAX
            self._attr_native_step = 1
            self._attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
            self._attr_device_class = NumberDeviceClass.TEMPERATURE

    def _program(self):
        c = self.coordinator
        return c.boil_program if self._boil else c.heat_program

    @property
    def native_value(self) -> float:
        value = getattr(self._program(), self._field)
        return value / 60 if self._field == "keep_warm_minutes" else value

    async def async_set_native_value(self, value: float) -> None:
        stored = round(value * 60) if self._field == "keep_warm_minutes" else int(value)
        if self._field == "temperature" and HEAT_MAX < stored < BOIL_TEMPERATURE:
            raise ServiceValidationError(
                f"Choose {HEAT_MIN}–{HEAT_MAX} °C, or {BOIL_TEMPERATURE} °C to boil"
            )
        await self.coordinator.async_set_preset(self._boil, **{self._field: stored})


# ----------------------------------------------------------------- switches


def switches(c: WifiKettleCoordinator) -> list[SwitchEntity]:
    entities: list[SwitchEntity] = [PresetKeepWarmSwitch(c, "heat_keep_warm", False)]
    if not c.kettle_3_pro:
        entities.append(PresetKeepWarmSwitch(c, "boil_keep_warm", True))
    for key, prop, icon, category in (
        ("memory", "lift_remember_temp", "mdi:memory", EntityCategory.CONFIG),
        ("boiling_reminder", "boiling_reminder", "mdi:bell-ring-outline", EntityCategory.CONFIG),
        ("keep_warm_reminder", "keep_warm_reminder", "mdi:bell-outline", EntityCategory.CONFIG),
        ("do_not_disturb", "no_disturb", "mdi:volume-off", EntityCategory.CONFIG),
        ("knob_temperature_modes", "custom_knob_temp", "mdi:knob", EntityCategory.CONFIG),
        ("power", "on", "mdi:power", None),
    ):
        if c.has(prop):
            entities.append(PropertySwitch(c, key, prop, icon, category))
    return entities


class PropertySwitch(_WifiEntity, SwitchEntity):
    def __init__(self, c, key: str, prop: str, icon: str, category) -> None:
        super().__init__(c, key)
        self._prop = prop
        self._attr_icon = icon
        self._attr_entity_category = category

    @property
    def is_on(self) -> bool | None:
        value = self.coordinator.get(self._prop)
        return None if value is None else bool(value)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set(self._prop, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set(self._prop, False)


class PresetKeepWarmSwitch(_WifiEntity, SwitchEntity):
    """Keep warm after the stored Heat or Boil preset finishes."""

    _attr_icon = "mdi:kettle-steam"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, c: WifiKettleCoordinator, key: str, boil: bool) -> None:
        super().__init__(c, key)
        self._boil = boil

    @property
    def is_on(self) -> bool:
        c = self.coordinator
        return (c.boil_program if self._boil else c.heat_program).keep_warm

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_preset(self._boil, keep_warm=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_preset(self._boil, keep_warm=False)


# ------------------------------------------------------------------ buttons


def buttons(c: WifiKettleCoordinator) -> list[ButtonEntity]:
    return [
        StartButton(c, "boil", "Boil", "mdi:kettle"),
        StartButton(c, "heat", "Heat", "mdi:thermometer-chevron-up"),
        StopButton(c, "stop"),
    ]


class StartButton(_WifiEntity, ButtonEntity):
    def __init__(self, c: WifiKettleCoordinator, key: str, mode: str, icon: str) -> None:
        super().__init__(c, key)
        self._mode = mode
        self._attr_icon = icon

    async def async_press(self) -> None:
        await self.coordinator.async_start(self._mode)


class StopButton(_WifiEntity, ButtonEntity):
    _attr_icon = "mdi:stop"

    async def async_press(self) -> None:
        await self.coordinator.async_stop()


# ------------------------------------------------------------------- select


def selects(c: WifiKettleCoordinator) -> list[SelectEntity]:
    return [ModeSelect(c, "mode")]


class ModeSelect(_WifiEntity, SelectEntity):
    """Start a mode by choosing it, or stop with Off. Shows what's running."""

    _attr_icon = "mdi:playlist-play"

    @property
    def options(self) -> list[str]:
        return [MODE_OFF, *self.coordinator.mode_names]

    @property
    def current_option(self) -> str | None:
        running = self.coordinator.running_mode
        if running is None:
            return MODE_OFF
        # Started on the kettle itself: not one of the options.
        return running if running in self.options else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        return {
            "modes": [
                {
                    "name": m.label,
                    "temperature": m.temperature,
                    "keep_warm": m.keep_warm,
                    "keep_warm_temperature": m.keep_warm_temperature,
                    "keep_warm_hours": m.keep_warm_minutes / 60,
                }
                for m in (c.boil_program, c.heat_program, *c.custom_modes)
            ]
        }

    async def async_select_option(self, option: str) -> None:
        if option == MODE_OFF:
            await self.coordinator.async_stop()
        else:
            await self.coordinator.async_start(option)


# ------------------------------------------------------------------- events

EVENT_HEATING_STARTED = "heating_started"
EVENT_BOIL_FINISHED = "boil_finished"
EVENT_TARGET_REACHED = "target_reached"
EVENT_KEEP_WARM_FINISHED = "keep_warm_finished"
EVENT_STOPPED = "stopped"


def events(c: WifiKettleCoordinator) -> list[EventEntity]:
    return [HeatingCycleEvent(c, "heating_cycle"), FaultEvent(c, "fault")]


class HeatingCycleEvent(_WifiEntity, EventEntity):
    """Made from status changes: the kettle sends its own events only to the cloud."""

    _attr_event_types = [
        EVENT_HEATING_STARTED,
        EVENT_BOIL_FINISHED,
        EVENT_TARGET_REACHED,
        EVENT_KEEP_WARM_FINISHED,
        EVENT_STOPPED,
    ]

    def __init__(self, c: WifiKettleCoordinator, key: str) -> None:
        super().__init__(c, key)
        self._prev: int | None = None

    @callback
    def _handle_coordinator_update(self) -> None:
        status = self.coordinator.get("status")
        prev, self._prev = self._prev, status
        if prev is not None and status is not None and status != prev:
            c = self.coordinator
            event = _cycle_event(prev, status, c.get("target_temperature"), c.get("temperature"))
            if event:
                self._trigger_event(event, {"temperature": self.coordinator.get("temperature")})
        super()._handle_coordinator_update()


# Water this close to the target counts as reached; the sensor lags the heater.
_REACHED_MARGIN = 3


def _cycle_event(prev: int, status: int, target: int | None, temp: int | None) -> str | None:
    heating = (STATUS_HEATING, STATUS_BOILING)
    if status in heating and prev not in heating:
        return EVENT_HEATING_STARTED
    if prev in heating and status in (STATUS_COOLING, STATUS_KEEP_WARM, STATUS_IDLE):
        boil = prev == STATUS_BOILING or target == BOIL_TEMPERATURE
        # Cooling down only follows a boil above the keep-warm temperature.
        if status == STATUS_COOLING:
            return EVENT_BOIL_FINISHED
        if status == STATUS_KEEP_WARM:
            return EVENT_BOIL_FINISHED if boil else EVENT_TARGET_REACHED
        if target is not None and temp is not None and temp >= target - _REACHED_MARGIN:
            return EVENT_BOIL_FINISHED if boil else EVENT_TARGET_REACHED
        return EVENT_STOPPED
    if prev in (STATUS_COOLING, STATUS_KEEP_WARM) and status == STATUS_IDLE:
        return EVENT_KEEP_WARM_FINISHED
    return None


class FaultEvent(_WifiEntity, EventEntity):
    _attr_event_types = ["fault", "fault_cleared"]

    def __init__(self, c: WifiKettleCoordinator, key: str) -> None:
        super().__init__(c, key)
        self._prev: int | None = None

    @callback
    def _handle_coordinator_update(self) -> None:
        fault = self.coordinator.get("fault")
        prev, self._prev = self._prev, fault
        if prev is not None and fault is not None and bool(fault) != bool(prev):
            self._trigger_event("fault" if fault else "fault_cleared", {"raw_code": fault})
        super()._handle_coordinator_update()
