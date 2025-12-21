
"""Sensor platform for Mi Kettle Pro integration."""

from __future__ import annotations

from homeassistant.components.sensor import (
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTemperature
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, CONF_TEMPERATURE_UNIT, MI_ACTION_MAP, CUSTOME_MODE_ACTION_MAP
from .coordinator import MiKettleProCoordinator

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Mi Kettle Pro sensors from a config entry."""
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities([
        MiKettleProStatusSensor(coordinator),
        MiKettleProCurrentTemperatureSensor(coordinator, entry),
        MiKettleProModeSensor(coordinator),
    ])

class MiKettleProBaseSensor(CoordinatorEntity, SensorEntity):
    """Base sensor for Mi Kettle Pro."""
    
    def __init__(self, coordinator: MiKettleProCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = {
            "identifiers": {(DOMAIN, coordinator.entry.entry_id)},
            "name": coordinator.entry.data.get("device_name", "Mi Kettle Pro"),
            "manufacturer": "Xiaomi",
            "model": "Mi Kettle Pro",
        }
        self._attr_has_entity_name = True

class MiKettleProStatusSensor(MiKettleProBaseSensor):
    """Status sensor."""
    
    _attr_translation_key = "status"
    _attr_unique_id = "status"
    
    @property
    def unique_id(self):
        return f"{self.coordinator.mac_address}_status"

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        return self.coordinator.data.action

class MiKettleProCurrentTemperatureSensor(MiKettleProBaseSensor):
    """Temperature sensor."""
    
    _attr_device_class = "temperature"
    _attr_state_class = SensorStateClass.MEASUREMENT
    _attr_translation_key = "current_temperature"

    def __init__(self, coordinator, entry):
        super().__init__(coordinator)
        self._attr_native_unit_of_measurement = entry.data.get(
            CONF_TEMPERATURE_UNIT, UnitOfTemperature.CELSIUS
        )

    @property
    def unique_id(self):
        return f"{self.coordinator.mac_address}_current_temperature"

    @property
    def native_value(self):
         if not self.coordinator.data:
             return None
         return self.coordinator.data.current_temperature

class MiKettleProModeSensor(MiKettleProBaseSensor):
    """Mode sensor."""
    
    _attr_translation_key = "mode"
    
    @property
    def unique_id(self):
        return f"{self.coordinator.mac_address}_mode"
        
    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        return self.coordinator.data.mode_desc
