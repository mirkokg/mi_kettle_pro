import asyncio
import logging
from typing import Optional

from homeassistant.core import HomeAssistant, callback
from homeassistant.components import bluetooth
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_MAC
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator

from bleak_retry_connector import establish_connection, BleakClientWithServiceCache

from .const import DOMAIN, CONF_DEVICE_MODEL, CONF_DEVICE_TOKEN, RECONNECT_BACKOFF
from .kettle_base import KettleDevice, MiKettlePreset, MiKettleStatus
from .models import FAMILY_LEGACY, FAMILY_SPEC, KettleModel, get_model

_LOGGER = logging.getLogger(__name__)


class MiKettleProCoordinator(DataUpdateCoordinator[Optional[MiKettleStatus]]):

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry):
        self.entry = entry
        self.mac_address = entry.data[CONF_MAC]
        self.token = entry.data[CONF_DEVICE_TOKEN]
        self.model: KettleModel = get_model(entry.data.get(CONF_DEVICE_MODEL))
        # Which entities exist depends on the protocol family, known before connecting.
        self.capabilities: frozenset[str] = _driver_class(self.model).capabilities
        self.preset_hours_max: float = _driver_class(self.model).preset_hours_max
        self.preset_hours_min: float = _driver_class(self.model).preset_hours_min

        self.device: Optional[KettleDevice] = None
        self._client = None
        self._loop_task = None
        self._fail_count = 0
        self._adv_event: Optional[asyncio.Event] = None
        self._unregister_adv = None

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
        self._adv_event = asyncio.Event()
        # Wake the connect loop the instant the kettle advertises again, instead of
        # polling every 10s — faster recovery and no hammering a dead proxy.
        self._unregister_adv = bluetooth.async_register_callback(
            self.hass,
            self._on_advertisement,
            bluetooth.BluetoothCallbackMatcher(
                address=self.mac_address, connectable=True
            ),
            bluetooth.BluetoothScanningMode.PASSIVE,
        )
        self._loop_task = self.hass.async_create_background_task(
            self._connection_loop(),
            name=f"{DOMAIN}_connection_loop",
        )

    async def async_shutdown(self):
        """Cancel the loop AND gracefully disconnect the BLE link."""
        if self._unregister_adv:
            self._unregister_adv()
            self._unregister_adv = None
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
        if client is not None:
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
                    _LOGGER.debug(
                        "Device %s not advertising, waiting for it to appear...",
                        self.mac_address,
                    )
                    await self._wait_for_advertisement()
                    continue

                _LOGGER.debug("Connecting to %s...", self.mac_address)
                client = await establish_connection(
                    BleakClientWithServiceCache,
                    ble_device,
                    self.mac_address,
                    disconnected_callback=self._on_disconnected,
                    # Re-resolve the freshest BLEDevice on every retry so bleak picks
                    # the best available proxy/route instead of a stale snapshot.
                    ble_device_callback=lambda: bluetooth.async_ble_device_from_address(
                        self.hass, self.mac_address, connectable=True
                    ),
                )
                self._client = client

                if client.is_connected:
                    self.device = _create_device(self.model, client, self.token, self.mac_address)
                    self.device.register_callback(self._on_device_updated)
                    await self.device.connect()
                    _LOGGER.info("Connected and authenticated with %s (%s)", self.model.name, self.model.model)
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

    async def _wait_for_advertisement(self, timeout: float = 60.0):
        """Block until the kettle advertises again (woken by the BT callback), with a
        periodic fallback so we re-check even if no callback happens to fire."""
        if not self._adv_event:
            await asyncio.sleep(10)
            return
        self._adv_event.clear()
        try:
            await asyncio.wait_for(self._adv_event.wait(), timeout)
        except asyncio.TimeoutError:
            pass

    @callback
    def _on_advertisement(self, service_info, change):
        """Fired by HA bluetooth whenever the kettle is seen advertising."""
        if self._adv_event:
            self._adv_event.set()

    def _on_disconnected(self, client):
        _LOGGER.warning("Disconnected from %s", self.mac_address)
        self.async_update_listeners()

    @callback
    def _on_device_updated(self):
        """Fired by the device whenever status or presets change."""
        self.async_set_updated_data(self.status)


def _driver_class(model: KettleModel) -> type[KettleDevice]:
    if model.family == FAMILY_SPEC:
        from .kettle_spec import MiKettleSpecDevice
        return MiKettleSpecDevice
    if model.family == FAMILY_LEGACY:
        from .kettle_legacy import MiKettleLegacyDevice
        return MiKettleLegacyDevice
    from .mi_kettle_pro_ble import MiKettleProDevice
    return MiKettleProDevice


def _create_device(model: KettleModel, client, token: str, mac: str) -> KettleDevice:
    cls = _driver_class(model)
    if model.family == FAMILY_LEGACY:
        return cls(client, token, mac=mac, product_id=model.product_id)
    if model.family == FAMILY_SPEC:
        return cls(client, token, model=model.model)
    return cls(client, token)
