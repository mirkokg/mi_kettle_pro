
"""Button platform for Mi Kettle Pro integration."""

from __future__ import annotations

import logging
from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MiKettleProCoordinator
from .number import MiKettleProHeatTemperatureNumber, MiKettleProWarmTemperatureNumber

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Mi Kettle Pro buttons from a config entry."""
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]

    async_add_entities([
        MiKettleProHeatButton(coordinator, entry),
        MiKettleProWarmButton(coordinator, entry),
    ])

class MiKettleProBaseButton(CoordinatorEntity, ButtonEntity):
    """Base class for Mi Kettle Pro button entities."""
    _attr_has_entity_name = True

    def __init__(self, coordinator: MiKettleProCoordinator, entry: ConfigEntry) -> None:
        """Initialize."""
        super().__init__(coordinator)
        self._entry = entry
        self._attr_device_info = {
            "identifiers": {(DOMAIN, entry.entry_id)},
            "name": entry.data.get("device_name", "Mi Kettle Pro"),
            "manufacturer": "Xiaomi",
            "model": "Mi Kettle Pro",
        }

    @property
    def available(self) -> bool:
        return self.coordinator.last_update_success and self.coordinator.device and self.coordinator.device.is_login

    async def async_press(self) -> None:
        """Handle the button press."""
        if not self.available:
            _LOGGER.warning("Device not connected/authenticated")
            return
        await self._action()

    async def _action(self):
        raise NotImplementedError

class MiKettleProHeatButton(MiKettleProBaseButton):
    """Representation of a Mi Kettle Pro Heat button."""
    _attr_translation_key = "heat"
    _attr_unique_id = "heat"
    _attr_icon = "mdi:kettle-steam"
    
    @property
    def unique_id(self):
        return f"{self.coordinator.mac_address}_heat"

    async def _action(self):
        # Trigger heat mode with current configured temperature
        # We need to fetch current temperature setting from number entity logic or config options
        # For simplicity, we just trigger set_mode with current config if stored, 
        # or we might need to read it. 
        # But set_mode needs explicit arg.
        # Let's read the option from config entry
        from .const import CONF_HEAT_TEMPERATURE, DEFAULT_HEAT_TEMPERATURE
        temp = self._entry.options.get(CONF_HEAT_TEMPERATURE, self._entry.data.get(CONF_HEAT_TEMPERATURE, DEFAULT_HEAT_TEMPERATURE))
        await self.coordinator.device.set_mode(heat_temp=int(temp))


class MiKettleProWarmButton(MiKettleProBaseButton):
    """Representation of a Mi Kettle Pro warm button."""

    _attr_translation_key = "warm"
    _attr_unique_id = "warm"
    _attr_icon = "mdi:kettle"

    @property
    def unique_id(self):
        return f"{self.coordinator.mac_address}_warm"

    async def _action(self):
        from .const import CONF_WARM_TEMPERATURE, DEFAULT_WARM_TEMPERATURE
        temp = self._entry.options.get(CONF_WARM_TEMPERATURE, self._entry.data.get(CONF_WARM_TEMPERATURE, DEFAULT_WARM_TEMPERATURE))
        await self.coordinator.device.set_mode(warm_temp=int(temp))
