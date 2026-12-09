"""Select platform — active preset (AA01 gear) and warm mode (AA01 warmMode)."""
from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, PRESET_COUNT
from .coordinator import MiKettleProCoordinator
from .entity import MiKettleProEntity

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([
        MiKettleProActivePresetSelect(coordinator),
    ])


class MiKettleProActivePresetSelect(MiKettleProEntity, SelectEntity):
    """Choose the active preset (gear 0..4 shown as 1..5)."""

    _attr_translation_key = "active_preset"
    _attr_icon = "mdi:format-list-numbered"
    _attr_options = [str(i + 1) for i in range(PRESET_COUNT)]

    @property
    def unique_id(self):
        return f"{self._mac}_active_preset_select"

    @property
    def current_option(self):
        if not self.coordinator.status:
            return None
        gear = self.coordinator.status.gear
        return str(gear + 1) if 0 <= gear < PRESET_COUNT else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.device.set_gear(int(option) - 1)
        self.async_write_ha_state()
