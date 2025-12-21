
"""Number platform for Mi Kettle Pro integration."""

from __future__ import annotations

import logging
from homeassistant.components.number import (
    NumberEntity, NumberMode, NumberDeviceClass
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DOMAIN,
    CONF_HEAT_TEMPERATURE,
    CONF_WARM_TEMPERATURE,
    MIN_HEAT_TEMPERATURE,
    MAX_HEAT_TEMPERATURE,
    MIN_WARM_TEMPERATURE,
    MAX_WARM_TEMPERATURE,
    DEFAULT_HEAT_TEMPERATURE,
    DEFAULT_WARM_TEMPERATURE,
)
from .coordinator import MiKettleProCoordinator

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Mi Kettle Pro number entities from a config entry."""
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities([
        MiKettleProHeatTemperatureNumber(coordinator, entry),
        MiKettleProWarmTemperatureNumber(coordinator, entry),
    ])


class MiKettleProBaseNumber(CoordinatorEntity, NumberEntity):
    """Base class for Mi Kettle Pro number entities."""

    option_key = None
    _attr_has_entity_name = True
    _attr_mode = NumberMode.BOX
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _default_value = 50

    def __init__(self, coordinator: MiKettleProCoordinator, entry: ConfigEntry) -> None:
        """Initialize the base number entity."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": entry.data.get("device_name", "Mi Kettle Pro"),
            "manufacturer": "Xiaomi",
            "model": "Mi Kettle Pro",
        }
        
        # Initial value from options/data
        self._attr_native_value = int(
            entry.options.get(self.option_key, entry.data.get(self.option_key, self._default_value))
        )

    async def async_set_native_value(self, value: int) -> None:
        """Set the value."""
        self._attr_native_value = int(value)
        # Update config entry options
        new_options = {**self._entry.options, self.option_key: int(value)}
        self.hass.config_entries.async_update_entry(self._entry, options=new_options)
        
        # Send to device
        await self._send_value_to_device(int(value))
        
        self.async_write_ha_state()

    async def _send_value_to_device(self, value: int):
        raise NotImplementedError()

class MiKettleProHeatTemperatureNumber(MiKettleProBaseNumber):
    """Representation of a Mi Kettle Pro heat temperature number entity."""

    option_key = CONF_HEAT_TEMPERATURE
    _attr_translation_key = "heat_temperature"
    _attr_unique_id = "heat_temperature"
    _attr_native_min_value = MIN_HEAT_TEMPERATURE
    _attr_native_max_value = MAX_HEAT_TEMPERATURE
    _default_value = DEFAULT_HEAT_TEMPERATURE
    _attr_native_step = 1.0
    _attr_icon = "mdi:thermometer-high"

    @property
    def unique_id(self):
        return f"{self.coordinator.mac_address}_heat_temperature"

    async def _send_value_to_device(self, value: int):
        if self.coordinator.device and self.coordinator.device.is_login:
            await self.coordinator.device.set_mode(heat_temp=value)

class MiKettleProWarmTemperatureNumber(MiKettleProBaseNumber):
    """Representation of a Mi Kettle Pro warm temperature number entity."""

    option_key = CONF_WARM_TEMPERATURE
    _attr_translation_key = "warm_temperature"
    _attr_unique_id = "warm_temperature"
    _attr_native_min_value = MIN_WARM_TEMPERATURE
    _attr_native_max_value = MAX_WARM_TEMPERATURE
    _default_value = DEFAULT_WARM_TEMPERATURE
    _attr_native_step = 1.0
    _attr_icon = "mdi:water-thermometer"

    @property
    def unique_id(self):
        return f"{self.coordinator.mac_address}_warm_temperature"

    async def _send_value_to_device(self, value: int):
        if self.coordinator.device and self.coordinator.device.is_login:
            await self.coordinator.device.set_mode(warm_temp=value)
