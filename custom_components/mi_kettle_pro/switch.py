
"""Switch platform for Mi Kettle Pro integration."""

from __future__ import annotations

import logging
from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import MiKettleProCoordinator

_LOGGER = logging.getLogger(__name__)

async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up Mi Kettle Pro switches from a config entry."""
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]
    
    # We only add the switch if we have data or blindly add it
    async_add_entities([
        MiKettleProAutoKeepWarmSwitch(coordinator, entry)
    ])

class MiKettleProAutoKeepWarmSwitch(CoordinatorEntity, SwitchEntity):
    """Representation of a Mi Kettle Pro auto keep-warm switch."""

    _attr_has_entity_name = True
    _attr_translation_key = "auto_keep_warm"
    _attr_unique_id = "auto_keep_warm_after_liftoff"
    _attr_icon = "mdi:kettle-steam"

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
    def unique_id(self):
        return f"{self.coordinator.mac_address}_auto_keep_warm"

    @property
    def is_on(self) -> bool | None:
        """Return true if the switch is on."""
        if not self.coordinator.data:
            return None
        return self.coordinator.data.warm_after_take_off

    async def async_turn_on(self, **kwargs):
        """Turn the switch on."""
        # Protocol detail unknown for this specific toggle.
        _LOGGER.warning("Turn on Auto Keep Warm not implemented in protocol yet")

    async def async_turn_off(self, **kwargs):
        """Turn the switch off."""
        _LOGGER.warning("Turn off Auto Keep Warm not implemented in protocol yet")
