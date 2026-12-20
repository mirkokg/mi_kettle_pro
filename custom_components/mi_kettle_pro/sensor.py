"""Sensor platform for Mi Kettle Pro — all readable fields from AA02."""
from __future__ import annotations

from homeassistant.components import bluetooth
from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    EntityCategory,
    SIGNAL_STRENGTH_DECIBELS_MILLIWATT,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, CONF_TEMPERATURE_UNIT, MI_ACTION_MAP, MI_ERROR_MAP
from . import wifi_entities
from .entity import MiKettleProEntity
from .kettle_wifi import WifiKettleCoordinator
from .kettle_base import (
    CAP_DONE,
    CAP_ERROR,
    CAP_MEMORY,
    CAP_PRESET_SELECT,
    CAP_WARM_ELAPSED,
    CAP_WARM_MODE_RAW,
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinator, WifiKettleCoordinator):
        async_add_entities(wifi_entities.sensors(coordinator))
        return
    caps = coordinator.capabilities
    entities: list[SensorEntity] = [
        MiKettleProStatusSensor(coordinator),
        MiKettleProCurrentTemperatureSensor(coordinator, entry),
    ]
    if CAP_ERROR in caps:
        entities.append(MiKettleProErrorSensor(coordinator))
    if CAP_WARM_ELAPSED in caps:
        entities.append(MiKettleProKeepWarmElapsedSensor(coordinator))
    # Diagnostics — raw firmware fields, hidden by default.
    if CAP_PRESET_SELECT in caps:
        entities.append(MiKettleProActivePresetSensor(coordinator))
    if CAP_WARM_MODE_RAW in caps:
        entities.append(MiKettleProWarmModeSensor(coordinator))
    if CAP_MEMORY in caps:
        entities.append(MiKettleProMemorySensor(coordinator))
    if CAP_DONE in caps:
        entities.append(MiKettleProDoneSensor(coordinator))
    entities += [
        MiKettleProFirmwareVersionSensor(coordinator),
        MiKettleProSignalStrengthSensor(coordinator),
    ]
    async_add_entities(entities)


def _in_options(value, options):
    """Home Assistant rejects an enum sensor value that is not one of its options,
    and the entity then stops updating. A code the integration doesn't know
    (e.g. a Viomi kettle's error bitmask) shows as unknown; raw_code keeps it."""
    return value if value in options else None


class _StatusSensor(MiKettleProEntity, SensorEntity):
    """Base for sensors sourced from the AA02 status."""

    _key: str = ""

    @property
    def unique_id(self):
        return f"{self._mac}_{self._key}"


class MiKettleProStatusSensor(_StatusSensor):
    _key = "status"
    _attr_translation_key = "status"
    _attr_device_class = "enum"
    _attr_options = list(MI_ACTION_MAP.values())

    @property
    def native_value(self):
        status = self.coordinator.status
        return _in_options(status.action, self._attr_options) if status else None

    @property
    def extra_state_attributes(self):
        # model/family let the card pick the layout the Mi Home app uses for this kettle.
        attrs = {"model": self.coordinator.model.model, "family": self.coordinator.model.family}
        if self.coordinator.status:
            attrs["raw_code"] = self.coordinator.status.status_code
        return attrs


class MiKettleProCurrentTemperatureSensor(_StatusSensor):
    _key = "current_temperature"
    _attr_translation_key = "current_temperature"
    _attr_device_class = "temperature"
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator, entry):
        super().__init__(coordinator)
        self._attr_native_unit_of_measurement = entry.data.get(
            CONF_TEMPERATURE_UNIT, UnitOfTemperature.CELSIUS
        )

    @property
    def native_value(self):
        return self.coordinator.status.current_temperature if self.coordinator.status else None


class MiKettleProErrorSensor(_StatusSensor):
    _key = "error"
    _attr_translation_key = "error"
    _attr_device_class = "enum"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_options = list(MI_ERROR_MAP.values())

    @property
    def native_value(self):
        status = self.coordinator.status
        return _in_options(status.error, self._attr_options) if status else None

    @property
    def extra_state_attributes(self):
        if not self.coordinator.status:
            return None
        return {"raw_code": self.coordinator.status.error_code}


class MiKettleProKeepWarmElapsedSensor(_StatusSensor):
    _key = "keep_warm_elapsed"
    _attr_translation_key = "keep_warm_elapsed"
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_icon = "mdi:timer-sand"

    @property
    def native_value(self):
        return self.coordinator.status.warm_minutes if self.coordinator.status else None


class MiKettleProActivePresetSensor(_StatusSensor):
    _key = "active_preset"
    _attr_translation_key = "active_preset"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:format-list-numbered"

    @property
    def native_value(self):
        # gear 0..4 -> preset 1..5
        status = self.coordinator.status
        return status.gear + 1 if status and status.gear is not None else None


class MiKettleProWarmModeSensor(_StatusSensor):
    """Raw AA02 byte 6 (warmMode). The app exposes this as the
    'Automatic heat preservation after boiling' switch; shown here as the raw
    firmware byte because the field is unclamped (can hold values beyond 0/1)."""

    _key = "warm_mode"
    _attr_translation_key = "warm_mode"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:numeric"

    # Decode of the unclamped byte (firmware-verified values; see docs/07).
    _MEANING = {
        0: "off",
        1: "auto keep-warm after boiling",
        0xA5: "boil-patch sentinel (0xA5)",
    }

    @property
    def native_value(self):
        return self.coordinator.status.warm_mode if self.coordinator.status else None

    @property
    def extra_state_attributes(self):
        if not self.coordinator.status:
            return None
        value = self.coordinator.status.warm_mode
        return {"interpretation": self._MEANING.get(value, "custom / unclamped")}


class MiKettleProMemorySensor(_StatusSensor):
    _key = "memory"
    _attr_translation_key = "memory_state"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:content-save-cog"

    @property
    def native_value(self):
        if not self.coordinator.status or self.coordinator.status.memory is None:
            return None
        return "on" if self.coordinator.status.memory else "off"


class MiKettleProDoneSensor(_StatusSensor):
    _key = "done"
    _attr_translation_key = "done"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:check-circle-outline"

    @property
    def native_value(self):
        if not self.coordinator.status or self.coordinator.status.done is None:
            return None
        return "yes" if self.coordinator.status.done else "no"


class MiKettleProFirmwareVersionSensor(MiKettleProEntity, SensorEntity):
    """Firmware revision read from GATT 2A28 (e.g. '4.1.0_0003')."""

    _attr_translation_key = "firmware_version"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:chip"

    @property
    def unique_id(self):
        return f"{self._mac}_firmware_version"

    @property
    def native_value(self):
        return self.coordinator.sw_version


class MiKettleProSignalStrengthSensor(MiKettleProEntity, SensorEntity):
    """BLE advertisement RSSI (available even while not connected)."""

    _attr_translation_key = "signal_strength"
    _attr_device_class = SensorDeviceClass.SIGNAL_STRENGTH
    _attr_native_unit_of_measurement = SIGNAL_STRENGTH_DECIBELS_MILLIWATT
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False

    @property
    def unique_id(self):
        return f"{self._mac}_signal_strength"

    def _service_info(self):
        return bluetooth.async_last_service_info(self.hass, self._mac, connectable=True)

    @property
    def native_value(self):
        info = self._service_info()
        return info.rssi if info else None

    @property
    def available(self) -> bool:
        return self._service_info() is not None
