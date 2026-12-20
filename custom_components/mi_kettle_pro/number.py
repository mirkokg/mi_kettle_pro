"""Number platform — all 5 presets: temperature + keep-warm time (AA04)."""
from __future__ import annotations

import logging

from homeassistant.components.number import NumberEntity, NumberMode, NumberDeviceClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import (
    DOMAIN,
    PRESET_COUNT,
    MIN_PRESET_TEMP,
    MAX_PRESET_TEMP,
    PRESET_TEMP_STEP,
    MIN_PRESET_HOURS,
)
from .coordinator import MiKettleProCoordinator
from . import wifi_entities
from .entity import MiKettleProEntity
from .kettle_wifi import WifiKettleCoordinator
from .kettle_base import CAP_KEEP_WARM_HOURS, CAP_KEEP_WARM_TEMP, CAP_PRESETS
from .kettle_legacy import KEEP_WARM_HOURS_MAX, KEEP_WARM_HOURS_MIN, KEEP_WARM_TEMP_MAX, KEEP_WARM_TEMP_MIN

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinator, WifiKettleCoordinator):
        async_add_entities(wifi_entities.numbers(coordinator))
        return
    caps = coordinator.capabilities
    entities: list[NumberEntity] = []
    if CAP_PRESETS in caps:
        for i in range(PRESET_COUNT):
            entities.append(MiKettleProPresetTemperature(coordinator, i))
            entities.append(MiKettleProPresetDuration(coordinator, i))
    if CAP_KEEP_WARM_TEMP in caps:
        entities.append(MiKettleKeepWarmTemperature(coordinator))
    if CAP_KEEP_WARM_HOURS in caps:
        entities.append(MiKettleKeepWarmHours(coordinator))
    async_add_entities(entities)


class _PresetNumber(MiKettleProEntity, NumberEntity):
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: MiKettleProCoordinator, index: int) -> None:
        super().__init__(coordinator)
        self._index = index
        self._preset_no = index + 1

    def _preset(self):
        presets = self.coordinator.presets
        if presets and 0 <= self._index < len(presets):
            return presets[self._index]
        return None


class MiKettleProPresetTemperature(_PresetNumber):
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = MIN_PRESET_TEMP
    _attr_native_max_value = MAX_PRESET_TEMP
    _attr_native_step = PRESET_TEMP_STEP
    _attr_icon = "mdi:thermometer"

    def __init__(self, coordinator, index):
        super().__init__(coordinator, index)
        self._attr_translation_key = "preset_temperature"
        self._attr_translation_placeholders = {"preset": str(self._preset_no)}

    @property
    def unique_id(self):
        return f"{self._mac}_preset{self._preset_no}_temperature"

    @property
    def native_value(self):
        p = self._preset()
        return p.temperature if p else None

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.device.set_preset(self._index, temperature=int(value))
        self.async_write_ha_state()


class MiKettleProPresetDuration(_PresetNumber):
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_native_min_value = MIN_PRESET_HOURS
    _attr_native_step = 0.5
    _attr_icon = "mdi:timer"

    def __init__(self, coordinator, index):
        super().__init__(coordinator, index)
        # 24 h on v9-v12, 12 h on v13-v16 (see KettleDevice.preset_hours_max)
        self._attr_native_max_value = coordinator.preset_hours_max
        self._attr_native_min_value = coordinator.preset_hours_min
        self._attr_translation_key = "preset_duration"
        self._attr_translation_placeholders = {"preset": str(self._preset_no)}

    @property
    def unique_id(self):
        return f"{self._mac}_preset{self._preset_no}_duration"

    @property
    def native_value(self):
        p = self._preset()
        return p.hours if p else None

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.device.set_preset(self._index, hours=float(value))
        self.async_write_ha_state()


class MiKettleKeepWarmTemperature(MiKettleProEntity, NumberEntity):
    """Keep-warm temperature (v1-v7, AA01 byte 1)."""

    _attr_translation_key = "keep_warm_temperature"
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_native_min_value = KEEP_WARM_TEMP_MIN
    _attr_native_max_value = KEEP_WARM_TEMP_MAX
    _attr_native_step = 1   # v1-v5 app uses 5° steps, v6/v7 1°; the kettle takes both
    _attr_mode = NumberMode.SLIDER
    _attr_icon = "mdi:thermometer"

    @property
    def unique_id(self):
        return f"{self._mac}_keep_warm_temperature"

    @property
    def native_value(self):
        status = self.coordinator.status
        return status.target_temperature if status else None

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.device.set_keep_warm(temperature=int(value))
        self.async_write_ha_state()


class MiKettleKeepWarmHours(MiKettleProEntity, NumberEntity):
    """How long to keep warm (v1-v7, AA04, half-hour steps)."""

    _attr_translation_key = "keep_warm_hours"
    _attr_native_unit_of_measurement = UnitOfTime.HOURS
    _attr_native_min_value = KEEP_WARM_HOURS_MIN
    _attr_native_max_value = KEEP_WARM_HOURS_MAX
    _attr_native_step = 0.5
    _attr_mode = NumberMode.BOX
    _attr_icon = "mdi:timer"

    @property
    def unique_id(self):
        return f"{self._mac}_keep_warm_hours"

    @property
    def native_value(self):
        status = self.coordinator.status
        return status.keep_warm_hours if status else None

    async def async_set_native_value(self, value: float) -> None:
        await self.coordinator.device.set_keep_warm_hours(float(value))
        self.async_write_ha_state()
