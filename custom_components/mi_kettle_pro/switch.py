"""Switch platform — memory + reboil flags (AA05 [memory, reboil])."""
from __future__ import annotations

import logging

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from . import wifi_entities
from .entity import MiKettleProEntity
from .kettle_wifi import WifiKettleCoordinator
from .kettle_base import CAP_MEMORY, CAP_NO_REBOIL, CAP_REBOIL, CAP_WARM_AFTER_BOIL

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinator, WifiKettleCoordinator):
        async_add_entities(wifi_entities.switches(coordinator))
        return
    caps = coordinator.capabilities
    entities: list[SwitchEntity] = []
    if CAP_WARM_AFTER_BOIL in caps:
        entities.append(MiKettleProWarmAfterBoilSwitch(coordinator))
    if CAP_MEMORY in caps:
        entities.append(MiKettleProMemorySwitch(coordinator))
    if CAP_REBOIL in caps:
        entities.append(MiKettleProReboilSwitch(coordinator))
    if CAP_NO_REBOIL in caps:
        entities.append(MiKettleNoReboilSwitch(coordinator))
    async_add_entities(entities)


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
        status = self.coordinator.status
        if not status or status.warm_mode is None:
            return None
        return bool(status.warm_mode)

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
    """Reboil flag. Written via AA05 byte 1, reported back in AA02 byte 9 —
    the Mi Home plugin reads it from the status packet (datas[9]), same as
    memory (datas[10]), so it's a normal confirmable toggle."""

    _attr_translation_key = "reboil"
    _attr_icon = "mdi:kettle-steam-outline"

    @property
    def unique_id(self):
        return f"{self._mac}_reboil"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.status.reboil if self.coordinator.status else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.device.set_reboil(True)
        self.async_write_ha_state()

    async def async_turn_off(self, **kwargs):
        await self.coordinator.device.set_reboil(False)
        self.async_write_ha_state()


class MiKettleNoReboilSwitch(MiKettleProEntity, SwitchEntity):
    """v1-v7 "Do not boil again" (AA05, reported in AA02 byte 9)."""

    _attr_translation_key = "no_reboil"
    _attr_icon = "mdi:kettle-off-outline"

    @property
    def unique_id(self):
        return f"{self._mac}_no_reboil"

    @property
    def is_on(self) -> bool | None:
        return self.coordinator.status.no_reboil if self.coordinator.status else None

    async def async_turn_on(self, **kwargs):
        await self.coordinator.device.set_no_reboil(True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.device.set_no_reboil(False)
