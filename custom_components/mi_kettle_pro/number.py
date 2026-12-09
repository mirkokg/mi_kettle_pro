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
    MAX_PRESET_HOURS,
)
from .coordinator import MiKettleProCoordinator
from .entity import MiKettleProEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[NumberEntity] = []
    for i in range(PRESET_COUNT):
        entities.append(MiKettleProPresetTemperature(coordinator, i))
        entities.append(MiKettleProPresetDuration(coordinator, i))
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
    _attr_native_max_value = MAX_PRESET_HOURS
    _attr_native_step = 0.5
    _attr_icon = "mdi:timer"

    def __init__(self, coordinator, index):
        super().__init__(coordinator, index)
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
