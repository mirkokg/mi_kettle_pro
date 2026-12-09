"""Button platform (retired).

The former "Heat"/"Warm" buttons only rewrote preset slots — they did not
start heating (there is no BLE boil/heat-start command on stock firmware).
Preset editing now lives in the number + select platforms, so no buttons are
created. The platform is kept as a no-op for backwards compatibility; it is
not loaded by __init__.py.
"""
from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    return None
