from __future__ import annotations

import logging
import os
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant

from .coordinator import MiKettleProCoordinator
from .const import CONF_DEVICE_MODEL, DOMAIN
from .models import is_wifi

_LOGGER = logging.getLogger(__name__)

_PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.SENSOR,
    Platform.NUMBER,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.EVENT,
    Platform.WATER_HEATER,
]

# Lovelace card bundled with the integration — served and auto-loaded so no
# manual file copy or dashboard-resource registration is needed.
_CARD_FILENAME = "mi-kettle-pro-card.js"
_CARD_URL = f"/{DOMAIN}/{_CARD_FILENAME}"
_CARD_PATH = os.path.join(os.path.dirname(__file__), "frontend", _CARD_FILENAME)
_CARD_FLAG = "_card_registered"


async def _async_register_card(hass: HomeAssistant) -> None:
    """Serve the custom card and inject it into the frontend (once)."""
    if hass.data[DOMAIN].get(_CARD_FLAG):
        return
    try:
        from homeassistant.components.http import StaticPathConfig
        from homeassistant.components.frontend import add_extra_js_url
        from homeassistant.loader import async_get_integration

        await hass.http.async_register_static_paths(
            [StaticPathConfig(_CARD_URL, _CARD_PATH, False)]
        )
        try:
            integration = await async_get_integration(hass, DOMAIN)
            version = str(integration.version or "0")
        except Exception:  # pragma: no cover - version is only cache-busting
            version = "0"
        add_extra_js_url(hass, f"{_CARD_URL}?v={version}")
        hass.data[DOMAIN][_CARD_FLAG] = True
        _LOGGER.debug("Registered Mi Kettle Pro Lovelace card at %s", _CARD_URL)
    except Exception as err:  # pragma: no cover - never block entry setup
        _LOGGER.warning("Could not register Mi Kettle Pro card (%s); you can add it manually", err)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    hass.data.setdefault(DOMAIN, {})

    await _async_register_card(hass)

    if is_wifi(entry.data.get(CONF_DEVICE_MODEL)):
        from . import wifi_services
        from .kettle_wifi import WifiKettleCoordinator

        coordinator = WifiKettleCoordinator(hass, entry)
        wifi_services.async_register(hass)
    else:
        coordinator = MiKettleProCoordinator(hass, entry)
    await coordinator.async_setup()
    hass.data[DOMAIN][entry.entry_id] = coordinator

    await hass.config_entries.async_forward_entry_setups(entry, _PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    unload_ok = await hass.config_entries.async_unload_platforms(entry, _PLATFORMS)
    if unload_ok:
        coordinator: MiKettleProCoordinator | None = hass.data[DOMAIN].get(entry.entry_id)
        if coordinator:
            # Bluetooth: cancel the loop AND gracefully disconnect the link so the
            # kettle's single connection slot is freed immediately.
            await coordinator.async_shutdown()
        hass.data[DOMAIN].pop(entry.entry_id, None)
    return unload_ok
