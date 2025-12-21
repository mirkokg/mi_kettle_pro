import asyncio
import logging
from typing import Optional

from homeassistant.core import HomeAssistant, callback
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_MAC
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from bleak_retry_connector import establish_connection, BleakClientWithServiceCache

from .const import DOMAIN, DEFAULT_POLL_INTERVAL, CONF_DEVICE_TOKEN
from .mi_kettle_pro_ble import MiKettleProDevice, MiKettleStatus

_LOGGER = logging.getLogger(__name__)


class MiKettleProCoordinator(DataUpdateCoordinator[MiKettleStatus]):

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        self.entry = entry
        self.mac_address = entry.data[CONF_MAC]
        self.token = entry.data[CONF_DEVICE_TOKEN]
        self.poll_interval = DEFAULT_POLL_INTERVAL
        
        self.device: Optional[MiKettleProDevice] = None
        self._ble_device = None
        self._loop_task = None
        
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.mac_address}",
            update_interval=None,
        )

    async def _async_update_data(self):
        if not self.device or not self.device.is_connected:
            raise UpdateFailed("Device not connected")
        return self.data

    async def async_setup(self):
        self._loop_task = self.hass.async_create_background_task(
            self._connection_loop(),
            name=f"{DOMAIN}_connection_loop"
        )
        self.entry.async_on_unload(self._async_stop)

    @callback
    def _async_stop(self):
        if self._loop_task:
            self._loop_task.cancel()

    async def _connection_loop(self):
        while True:
            try:
                ble_device = bluetooth.async_ble_device_from_address(
                    self.hass, self.mac_address, connectable=True
                )
                
                if not ble_device:
                    _LOGGER.debug("Device %s not found, waiting...", self.mac_address)
                    await asyncio.sleep(10)
                    continue

                _LOGGER.debug("Connecting to %s...", self.mac_address)
                
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    ble_device,
                    self.mac_address,
                    disconnected_callback=self._on_disconnected
                )

                if client.is_connected:
                    self.device = MiKettleProDevice(client, self.token)
                    self.device.register_callback(self._on_device_status)
                    
                    try:
                        await self.device.connect()
                        _LOGGER.info("Connected and authenticated with Mi Kettle Pro")
                        
                        while client.is_connected:
                            await asyncio.sleep(self.poll_interval)

                    except Exception as e:
                        _LOGGER.error("Authentication/Setup failed: %s", e)
                        await client.disconnect()
                
            except asyncio.CancelledError:
                break
            except Exception as e:
                _LOGGER.error("Connection loop error: %s", e)
                
            await asyncio.sleep(5)

    def _on_disconnected(self, client):
        _LOGGER.warning("Disconnected from %s", self.mac_address)
        if self.device:
            self.device.unregister_callback(self._on_device_status)
        self.device = None
        self.async_set_updated_data(None)

    @callback
    def _on_device_status(self, status: MiKettleStatus):
        self.async_set_updated_data(status)
