"""Select platform — active preset (AA01 gear) and warm mode (AA01 warmMode)."""
from __future__ import annotations

import logging

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, PRESET_COUNT
from . import wifi_entities
from .entity import MiKettleProEntity
from .kettle_wifi import WifiKettleCoordinator
from .kettle_base import CAP_KEEP_WARM_TYPE, CAP_PRESET_SELECT

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinator, WifiKettleCoordinator):
        async_add_entities(wifi_entities.selects(coordinator))
        return
    caps = coordinator.capabilities
    entities: list[SelectEntity] = []
    if CAP_PRESET_SELECT in caps:
        entities.append(MiKettleProActivePresetSelect(coordinator))
    if CAP_KEEP_WARM_TYPE in caps:
        entities.append(MiKettleKeepWarmTypeSelect(coordinator))
    async_add_entities(entities)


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
        return str(gear + 1) if gear is not None and 0 <= gear < PRESET_COUNT else None

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.device.set_gear(int(option) - 1)
        self.async_write_ha_state()


class MiKettleKeepWarmTypeSelect(MiKettleProEntity, SelectEntity):
    """v1-v7: boil first and let it cool to the keep-warm temperature, or only heat up to it."""

    _attr_translation_key = "keep_warm_type"
    _attr_icon = "mdi:kettle-steam"
    _OPTIONS = {0: "boil_then_cool", 1: "heat_up"}
    _attr_options = list(_OPTIONS.values())

    @property
    def unique_id(self):
        return f"{self._mac}_keep_warm_type"

    @property
    def current_option(self):
        status = self.coordinator.status
        return self._OPTIONS.get(status.keep_warm_type) if status else None

    async def async_select_option(self, option: str) -> None:
        value = next(k for k, v in self._OPTIONS.items() if v == option)
        await self.coordinator.device.set_keep_warm(keep_warm_type=value)
        self.async_write_ha_state()

