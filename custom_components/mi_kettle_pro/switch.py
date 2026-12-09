"""Switch platform — memory + reboil flags (AA05 [memory, reboil])."""
from __future__ import annotations

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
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
        MiKettleProWarmAfterBoilSwitch(coordinator),
        MiKettleProMemorySwitch(coordinator),
        MiKettleProReboilSwitch(coordinator),
    ])


class MiKettleProWarmAfterBoilSwitch(MiKettleProEntity, SwitchEntity):
    """AA01 byte 1 — 'warmMode'. In the Mi Home app this is the toggle
    "Automatic heat preservation after boiling" (auto keep-warm once boiled).
    State reflected from AA02 byte 6. Firmware stores the byte unclamped;
    we write 1 (on) / 0 (off) to match the app."""

    _attr_translation_key = "warm_after_boil"
    _attr_icon = "mdi:kettle-steam"

    @property
    def unique_id(self):
        return f"{self._mac}_warm_after_boil"

    @property
    def is_on(self) -> bool | None:
        if not self.coordinator.status:
            return None
        return bool(self.coordinator.status.warm_mode)

    async def async_turn_on(self, **kwargs):
        await self.coordinator.device.set_warm_mode(1)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        await self.coordinator.device.set_warm_mode(0)
        self.async_write_ha_state()


class MiKettleProMemorySwitch(MiKettleProEntity, SwitchEntity):
    """AA05 byte 0 — 'memory' flag. State reflected from AA02 byte 10."""

    _attr_translation_key = "memory"
    _attr_icon = "mdi:content-save-cog"

    @property
    def unique_id(self):
        return f"{self._mac}_memory"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.status.memory if self.coordinator.status else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.device.set_memory(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        await self.coordinator.device.set_memory(False)
        self.async_write_ha_state()


class MiKettleProReboilSwitch(MiKettleProEntity, SwitchEntity):
    """AA05 byte 1 — 'reboil' flag.

    Write-only: firmware never refreshes AA02 byte 9, so the device cannot be
    read back. State is optimistic (last value we wrote this session).
    """

    _attr_translation_key = "reboil"
    _attr_icon = "mdi:kettle-steam-outline"
    _attr_assumed_state = True

    @property
    def unique_id(self):
        return f"{self._mac}_reboil"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.device.reboil if self.coordinator.device else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.device.set_reboil(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        await self.coordinator.device.set_reboil(False)
        self.async_write_ha_state()
