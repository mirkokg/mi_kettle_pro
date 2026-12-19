"""Button platform: Boil and Keep warm (patched firmware only).

The buttons act like the kettle's own two buttons (see remote_buttons.py).
They are created for Mi Smart Kettle Pro v9-v12 and are available only while
the connected kettle runs a patched firmware that understands the command:
stock firmware has no Bluetooth command that starts or stops heating.
"""
from __future__ import annotations

import logging

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import MiKettleProCoordinator
from .entity import MiKettleProEntity
from .kettle_base import CAP_REMOTE_BUTTONS
from .remote_buttons import BUTTON_BOIL, BUTTON_KEEP_WARM, CMD_BOIL, CMD_KEEP_WARM, ButtonError

_LOGGER = logging.getLogger(__name__)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]
    if CAP_REMOTE_BUTTONS not in coordinator.capabilities:
        return
    async_add_entities([
        MiKettleProBoilButton(coordinator),
        MiKettleProKeepWarmButton(coordinator),
    ])


class _KettleButton(MiKettleProEntity, ButtonEntity):
    _button: str
    _needs: str   # command the firmware must support for the button to be usable

    @property
    def unique_id(self):
        return f"{self._mac}_{self._button}_button"

    @property
    def available(self) -> bool:
        device = self.coordinator.device
        return bool(
            self.coordinator.connected and device and self._needs in device.remote_commands
        )

    async def async_press(self) -> None:
        device = self.coordinator.device
        if not self.coordinator.connected or device is None:
            raise HomeAssistantError("The kettle is not connected")
        try:
            await device.press_button(self._button)
        except ButtonError as err:
            raise HomeAssistantError(str(err)) from err
        except Exception as err:  # noqa: BLE001 - BLE write failed
            _LOGGER.warning("%s press failed: %s", self._button, err)
            raise HomeAssistantError(f"Could not reach the kettle: {err}") from err


class MiKettleProBoilButton(_KettleButton):
    """Boil when idle, stop when heating or keeping warm."""

    _attr_translation_key = "boil"
    _attr_icon = "mdi:kettle"
    _button = BUTTON_BOIL
    _needs = CMD_BOIL


class MiKettleProKeepWarmButton(_KettleButton):
    """Keep warm at the active preset when idle, off when keeping warm,
    switch to keep warm when boiling."""

    _attr_translation_key = "keep_warm"
    _attr_icon = "mdi:kettle-steam-outline"
    _button = BUTTON_KEEP_WARM
    _needs = CMD_KEEP_WARM
