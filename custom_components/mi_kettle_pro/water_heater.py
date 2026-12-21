"""Water heater platform: heat once to a chosen temperature (patched firmware).

Made for HomeKit: the HomeKit Bridge shows a water heater as a thermostat with
Off / Heat, a target temperature and the water temperature, so "heat the kettle
to 80 degrees" works from the Home app and Siri.

Heat starts a boil and Home Assistant stops it as soon as the water reaches the
target, then the entity goes back to Off by itself. A boil is used rather than
keep warm because keep warm only heats to one of the five presets and makes it
the active one; this way any temperature works and no setting changes. At
100 degrees it is an ordinary boil that the kettle ends itself.

If Home Assistant stops in the middle, the kettle just finishes the boil.
Needs the patched firmware 4.1.0_P004 (stock firmware has no stop command), so
the entity is only created once a kettle has reported that firmware.
"""
from __future__ import annotations

import logging
import time
from typing import Any

from homeassistant.components.water_heater import (
    STATE_ELECTRIC,
    WaterHeaterEntity,
    WaterHeaterEntityFeature,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, STATE_OFF, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.event import async_call_later
from homeassistant.helpers.restore_state import RestoreEntity

from .const import DOMAIN
from .entity import MiKettleProEntity
from .kettle_base import CAP_REMOTE_BUTTONS
from .kettle_wifi import WifiKettleCoordinator
from .remote_buttons import CMD_BOIL, CMD_STOP, STATUS_HEATING, ButtonError

_LOGGER = logging.getLogger(__name__)

MIN_TEMP = 40
MAX_TEMP = 100
DEFAULT_TARGET = 80
# A boil is never stopped below this: at 100 the kettle ends the boil itself.
BOIL_TEMP = 100
# After the boil command the kettle needs a moment to report "heating". If it
# hasn't by then, the start didn't take (lifted off the base, button pressed...).
START_GRACE_S = 5.0

ATTR_HEAT_TARGET = "heat_target"


def _unique_id(mac: str) -> str:
    return f"{mac}_heat_to_temperature"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinator, WifiKettleCoordinator):
        return
    if CAP_REMOTE_BUTTONS not in coordinator.capabilities:
        return
    registry = er.async_get(hass)
    added = False

    @callback
    def _add_if_patched() -> None:
        # Same as the buttons: created once a kettle reports the patched
        # firmware, and right away after a restart if it was created before.
        nonlocal added
        if added:
            return
        device = coordinator.device
        known = registry.async_get_entity_id(
            "water_heater", DOMAIN, _unique_id(coordinator.mac_address))
        if not known and not (device and CMD_STOP in device.remote_commands):
            return
        added = True
        async_add_entities([MiKettleProHeater(coordinator)])

    _add_if_patched()
    if not added:
        entry.async_on_unload(coordinator.async_add_listener(_add_if_patched))


class MiKettleProHeater(MiKettleProEntity, WaterHeaterEntity, RestoreEntity):
    """Heat once to the target temperature, then Off."""

    _attr_translation_key = "heat_to_temperature"
    _attr_icon = "mdi:kettle-steam"
    _attr_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_min_temp = MIN_TEMP
    _attr_max_temp = MAX_TEMP
    _attr_target_temperature_step = 1
    _attr_operation_list = [STATE_OFF, STATE_ELECTRIC]
    _attr_supported_features = (
        WaterHeaterEntityFeature.TARGET_TEMPERATURE
        | WaterHeaterEntityFeature.OPERATION_MODE
        | WaterHeaterEntityFeature.ON_OFF
    )

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = _unique_id(self._mac)
        self._target = DEFAULT_TARGET
        self._active = False
        self._started_at = 0.0
        self._seen_heating = False
        self._stopping = False
        self._cancel_grace = None

    async def async_will_remove_from_hass(self) -> None:
        self._cancel_timer()
        await super().async_will_remove_from_hass()

    def _cancel_timer(self) -> None:
        if self._cancel_grace is not None:
            self._cancel_grace()
            self._cancel_grace = None

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        # The target survives restarts; a heat in progress does not (the kettle
        # then just finishes its boil on its own).
        if (last := await self.async_get_last_state()) is not None:
            target = last.attributes.get(ATTR_TEMPERATURE)
            if isinstance(target, (int, float)) and MIN_TEMP <= target <= MAX_TEMP:
                self._target = int(target)

    # ------------------------------------------------------------------ state

    @property
    def _device(self):
        return self.coordinator.device

    @property
    def available(self) -> bool:
        device = self._device
        return bool(
            self.coordinator.connected and device
            and {CMD_BOIL, CMD_STOP} <= device.remote_commands
        )

    @property
    def current_temperature(self) -> float | None:
        status = self.coordinator.status
        return status.current_temperature if status else None

    @property
    def target_temperature(self) -> float:
        return self._target

    @property
    def current_operation(self) -> str:
        return STATE_ELECTRIC if self._active else STATE_OFF

    # --------------------------------------------------------------- commands

    async def async_set_temperature(self, **kwargs: Any) -> None:
        if (target := kwargs.get(ATTR_TEMPERATURE)) is not None:
            self._target = int(round(target))
            self.async_write_ha_state()
            if self._active:
                self._check_progress()

    async def async_set_operation_mode(self, operation_mode: str) -> None:
        if operation_mode == STATE_OFF:
            await self.async_turn_off()
        elif operation_mode == STATE_ELECTRIC:
            await self.async_turn_on()
        else:
            raise ServiceValidationError(f"Unknown operation mode {operation_mode}")

    async def async_turn_on(self, **kwargs: Any) -> None:
        temp = self.current_temperature
        if self._target < BOIL_TEMP and temp is not None and temp >= self._target:
            # Already hot enough: nothing to heat. Stay Off.
            _LOGGER.debug("Water at %s, target %s: not heating", temp, self._target)
            self._active = False
            self.async_write_ha_state()
            return
        device = self._device
        if not self.coordinator.connected or device is None:
            raise HomeAssistantError("The kettle is not connected")
        try:
            await device.start_heat()
        except ButtonError as err:
            raise HomeAssistantError(str(err)) from err
        except Exception as err:  # noqa: BLE001 - BLE write failed
            raise HomeAssistantError(f"Could not reach the kettle: {err}") from err
        self._active = True
        self._started_at = time.monotonic()
        self._seen_heating = False
        self.async_write_ha_state()
        # Re-check after the grace period even if the kettle reports nothing new.
        self._cancel_timer()
        self._cancel_grace = async_call_later(
            self.hass, START_GRACE_S + 0.5, self._grace_elapsed)
        self._check_progress()

    @callback
    def _grace_elapsed(self, _now) -> None:
        self._cancel_grace = None
        if self._active:
            self._check_progress()

    async def async_turn_off(self, **kwargs: Any) -> None:
        was_active = self._active
        self._cancel_timer()
        self._active = False
        self.async_write_ha_state()
        if was_active:
            await self._stop("turned off")

    # ---------------------------------------------------------------- progress

    @callback
    def _handle_coordinator_update(self) -> None:
        if self._active:
            self._check_progress()
        super()._handle_coordinator_update()

    @callback
    def _check_progress(self) -> None:
        status = self.coordinator.status
        if status is None:
            return
        if status.error_code:
            self._finish("kettle fault")
            return
        heating = status.status_code == STATUS_HEATING
        if heating:
            self._seen_heating = True
        temp = status.current_temperature
        if self._target < BOIL_TEMP and temp is not None and temp >= self._target:
            self._finish(f"reached {temp} °C", stop=heating)
            return
        if self._seen_heating and not heating:
            # Boil done, lifted off the base, or stopped on the kettle.
            self._finish("kettle stopped heating")
        elif not self._seen_heating and time.monotonic() - self._started_at > START_GRACE_S:
            self._finish("kettle did not start heating")

    @callback
    def _finish(self, why: str, stop: bool = False) -> None:
        _LOGGER.debug("Heat to %s °C finished: %s", self._target, why)
        self._cancel_timer()
        self._active = False
        self.async_write_ha_state()
        if stop:
            self.hass.async_create_task(self._stop(why))

    async def _stop(self, why: str) -> None:
        if self._stopping:
            return
        self._stopping = True
        try:
            if not await self._device.stop_heat():
                _LOGGER.warning("Heat to %s °C (%s): the kettle did not stop", self._target, why)
        except Exception as err:  # noqa: BLE001 - reported, nothing else to do
            _LOGGER.warning("Heat to %s °C (%s): stop failed: %s", self._target, why, err)
        finally:
            self._stopping = False
