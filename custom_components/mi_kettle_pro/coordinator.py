import asyncio
import logging
from typing import Optional

from homeassistant.core import HomeAssistant, callback
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_MAC
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from bleak_retry_connector import establish_connection, BleakClientWithServiceCache

from .const import DOMAIN, CONF_DEVICE_TOKEN, RECONNECT_BACKOFF
from .mi_kettle_pro_ble import MiKettleProDevice, MiKettleStatus, MiKettlePreset

_LOGGER = logging.getLogger(__name__)


class MiKettleProCoordinator(DataUpdateCoordinator[Optional[MiKettleStatus]]):

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        self.entry = entry
        self.mac_address = entry.data[CONF_MAC]
        self.token = entry.data[CONF_DEVICE_TOKEN]

        self.device: Optional[MiKettleProDevice] = None
        self._client = None
        self._loop_task = None
        self._fail_count = 0

        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}_{self.mac_address}",
            update_interval=None,
        )

    # -------------------------------------------------- derived state helpers

    @property
    def status(self) -> Optional[MiKettleStatus]:
        return self.device.status if self.device else None

    @property
    def presets(self) -> Optional[list[MiKettlePreset]]:
        return self.device.presets if self.device else None

    @property
    def sw_version(self) -> Optional[str]:
        return self.device.sw_version if self.device else None

    @property
    def device_info_fields(self) -> dict:
        """Static GAP/DIS identity read at connect (manufacturer/model/…)."""
        return self.device.dev_info if self.device else {}

    @property
    def connected(self) -> bool:
        return bool(self.device and self.device.is_login and self.device.is_connected)

    # ----------------------------------------------------------------- setup

    async def async_setup(self):
        self._loop_task = self.hass.async_create_background_task(
            self._connection_loop(),
            name=f"{DOMAIN}_connection_loop",
        )

    async def async_shutdown(self):
        """Cancel the loop AND gracefully disconnect the BLE link."""
        if self._loop_task:
            self._loop_task.cancel()
            try:
                await self._loop_task
            except asyncio.CancelledError:
                pass
            self._loop_task = None
        await self._cleanup_client(self._client)
        await super().async_shutdown()

    async def _cleanup_client(self, client):
        if self.device:
            try:
                await self.device.disconnect()
            except Exception:  # noqa: BLE001
                pass
        if client and client.is_connected:
            try:
                await client.disconnect()
            except Exception:  # noqa: BLE001
                pass
        self.device = None
        self._client = None

    # ----------------------------------------------------------- connect loop

    async def _connection_loop(self):
        while True:
            client = None
            try:
                ble_device = bluetooth.async_ble_device_from_address(
                    self.hass, self.mac_address, connectable=True
                )
                if not ble_device:
                    _LOGGER.debug("Device %s not advertising, waiting...", self.mac_address)
                    await asyncio.sleep(10)
                    continue

                _LOGGER.debug("Connecting to %s...", self.mac_address)
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    ble_device,
                    self.mac_address,
                    disconnected_callback=self._on_disconnected,
                )
                self._client = client

                if client.is_connected:
                    self.device = MiKettleProDevice(client, self.token)
                    self.device.register_callback(self._on_device_updated)
                    await self.device.connect()
                    _LOGGER.info("Connected and authenticated with Mi Kettle Pro")
                    self._fail_count = 0
                    self.async_update_listeners()
                    while client.is_connected:
                        await asyncio.sleep(1)

            except asyncio.CancelledError:
                break
            except Exception as e:  # noqa: BLE001
                self._fail_count += 1
                _LOGGER.warning("Connection/auth failed (%d): %s", self._fail_count, e)
            finally:
                await self._cleanup_client(client)

            # Back off — gives the kettle's post-drop "ghost session" time to
            # clear before we try to re-auth.
            idx = min(self._fail_count, len(RECONNECT_BACKOFF) - 1)
            await asyncio.sleep(RECONNECT_BACKOFF[idx])

    def _on_disconnected(self, client):
        _LOGGER.warning("Disconnected from %s", self.mac_address)
        self.async_update_listeners()

    @callback
    def _on_device_updated(self):
        """Fired by the device whenever status or presets change."""
        self.async_set_updated_data(self.status)
