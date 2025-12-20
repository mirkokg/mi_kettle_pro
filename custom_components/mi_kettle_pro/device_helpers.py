"""
Bluetooth helpers for Mi Kettle Pro integration.
"""

from __future__ import annotations

import asyncio
import logging

from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_DEVICE_MODEL, CONF_MAC, DOMAIN
from .device.mikettle_pro import MiKettlePro
from .device_config import SUPPORTED_DEVICES, get_device_model

_LOGGER = logging.getLogger(__name__)


class MiKettleProManager:
    """Manager for Mi Kettle Pro Link connection and data handling."""
    _update_task: None
    _stop_future: None
    device_model: str
    device_parser: None

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        conn_type: str,

    ) -> None:
        """Initialize the Bluetooth manager."""
        self.hass = hass
        self.entry = entry
        self.mac_address = self.entry.data[CONF_MAC]
        self.device_model = self.entry.options.get(CONF_DEVICE_MODEL)
        self.conn_type = conn_type
        # We always use ble via HA components now
        self.ble_client = None

    async def async_setup(self) -> bool:
        device_name = await self.async_fetch_device_name()
        if not device_name:
             _LOGGER.error("Could not find device with address %s", self.mac_address)
             return False

        if not self.device_model:
            self.device_model = get_device_model(device_name)
        if self.device_model in SUPPORTED_DEVICES:
            # cache device model in options
            new_options = {
                **self.entry.options,
                CONF_DEVICE_MODEL: self.device_model
            }
            self.hass.config_entries.async_update_entry(
                self.entry,
                options=new_options
            )
        else:
            msg = (
                f"Unsupport device, mac: [{self.mac_address}], "
                f"device_name: [{device_name}], device_model: [{self.device_model}]"
            )
            _LOGGER.error(msg)
            raise MiKettleNotSupportException(msg)            

        # store device_model
        self.hass.data[DOMAIN][f"{self.entry.entry_id}_device_model"] = self.device_model

        # Create device instance
        if self.device_model == "mi_kettle_pro":
            _LOGGER.info(
                "Setup device success, mac %s, device_name %s, "
                "use %s as device parser",
                self.mac_address,
                device_name,
                self.device_model
            )
            self.device_parser = MiKettlePro(
                hass=self.hass,
                ble_client=self.ble_client,
                mac_address=self.mac_address,
                device_token=self.entry.data["device_token"],
                poll_interval=self.entry.data.get("poll_interval", 30),
                entry_id=self.entry.entry_id
            )
        else:
            msg = (
                f"Unsupport device, mac: [{self.mac_address}], "
                f"device_name: [{device_name}]"
            )
            _LOGGER.error(msg)
            raise MiKettleNotSupportException(msg)
        return True

    async def async_start(self) -> None:
        """Start the Bluetooth manager."""
        _LOGGER.info("Starting Mi Kettle Pro Bluetooth manager")
        self._stop_future = self.hass.loop.create_future()
        self.device_parser.loop_active = True
        task_name = f"mikettle_pro_update_loop_{self.mac_address}"
        self._update_task = self.hass.async_create_background_task(
            self.device_parser.async_update_loop(),
            task_name
        )

    async def async_stop(self) -> None:
        """Stop the Bluetooth manager."""
        _LOGGER.info("Stopping Mi Kettle Pro Bluetooth manager")
        if self._stop_future and not self._stop_future.done():
            self._stop_future.set_result(None)
        if self._update_task:
            self._update_task.cancel()
            try:
                await self._update_task
            except asyncio.CancelledError:
                # Task cancellation is expected
                pass
        self.device_parser.loop_active = False
        await self.device_parser.async_disconnect()

    async def async_fetch_device_name(self):
        """Fetch device name using HA Bluetooth."""
        client = bluetooth.async_ble_device_from_address(
            self.hass, self.mac_address, connectable=True
        )
        if client:
            self.ble_client = client
            return client.name or "Mi Kettle Pro"
        
        _LOGGER.warning("Unable to find device %s via Home Assistant Bluetooth", self.mac_address)
        return None

class MiKettleNotSupportException(Exception):
    def __init__(self, message="Model Not Support"):
        self.message = message
        super().__init__(self.message)

    def __str__(self):
        return f"MiKettleNotSupportException: {self.message}"
