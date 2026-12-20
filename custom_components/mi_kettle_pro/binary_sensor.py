"""Binary sensor platform for Mi Kettle Pro: BLE connection state.

"Connected" means the link is up and the mible login succeeded, i.e. the
integration can read status and send commands. It stays available itself,
so the history shows when the link dropped.

A disconnect can be a lifted kettle (the handle board is powered by the base),
a power cut, a range problem or another client. This sensor does not try to
tell those apart.
"""
from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from . import wifi_entities
from .entity import MiKettleProEntity
from .kettle_wifi import WifiKettleCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinator, WifiKettleCoordinator):
        async_add_entities(wifi_entities.binary_sensors(coordinator) + [MiKettleProConnectedSensor(coordinator)])
        return
    async_add_entities([MiKettleProConnectedSensor(coordinator)])


class MiKettleProConnectedSensor(MiKettleProEntity, BinarySensorEntity):
    _attr_translation_key = "connected"
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    @property
    def unique_id(self):
        return f"{self._mac}_connected"

    @property
    def available(self) -> bool:
        return True

    @property
    def is_on(self) -> bool:
        return self.coordinator.connected
