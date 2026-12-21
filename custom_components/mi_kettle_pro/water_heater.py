"""Water heater platform: bring the water to a chosen temperature once.

Made for HomeKit: the HomeKit Bridge shows a water heater as a thermostat with
Off / Heat, a target temperature and the water temperature, so "heat the kettle
to 80 degrees" works from the Home app and Siri.

Switched on - or given a new temperature, which also switches it on - it ends
as soon as the water reaches the target and goes back to Off by itself:

- Colder water, target below 100 degrees: keep warm, with the active preset
  set to the target for the run. The kettle then eases off near the target
  itself instead of heating at full power, so it overshoots less than a
  stopped boil. Home Assistant stops it once the target is reached and puts
  the preset temperature back. (91-99 is experimental: the app's presets end
  at 90.)
- Target 100: an ordinary boil that the kettle ends itself.
- A run that hasn't reached its target after MAX_RUN_S is stopped (water near
  boiling may never settle at 95-99, e.g. at altitude).
- Hotter water: nothing is switched on; it stays on until the water has cooled
  to the target, then Off. Handy as a "the water is at 80" signal.

If Home Assistant restarts in the middle of a keep-warm run, the preset
temperature is put back (and the run stopped) the next time the kettle
connects. Needs the patched firmware 4.1.0_P004 (stock firmware has no stop
command), so the entity is only created once a kettle has reported it.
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
from homeassistant.helpers.restore_state import ExtraStoredData, RestoredExtraData, RestoreEntity

from .const import DOMAIN
from .entity import MiKettleProEntity
from .kettle_base import CAP_REMOTE_BUTTONS
from .kettle_wifi import WifiKettleCoordinator
from .remote_buttons import (
    CMD_BOIL,
    CMD_KEEP_WARM,
    CMD_STOP,
    STATUS_IDLE,
    STATUS_KEEP_WARM_CYCLE,
    ButtonError,
)

_LOGGER = logging.getLogger(__name__)

MIN_TEMP = 40
MAX_TEMP = 100
DEFAULT_TARGET = 80
# A boil is never stopped at this temperature: the kettle ends it itself.
BOIL_TEMP = 100
# After the start command the kettle needs a moment to report that it runs
# (keep warm spends ~2 s choosing the temperature first). If it hasn't by then,
# the start didn't take (lifted off the base, button pressed...).
START_GRACE_S = 8.0
# Safety limit for one run. A full kettle boils in well under 10 minutes.
MAX_RUN_S = 15 * 60

MODE_HEAT = "heat"
MODE_COOL = "cool"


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
    """Bring the water to the target once, then Off."""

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
        self._mode: str | None = None          # MODE_HEAT / MODE_COOL while on
        self._started_at = 0.0
        self._seen_running = False
        # (preset, original temperature) while a keep-warm run has changed it.
        # Stored across restarts so it is always put back.
        self._restore: tuple[int, int] | None = None
        self._recovering = False
        self._ending = False
        self._cancel_grace = None
        self._cancel_limit = None

    # ------------------------------------------------------------- lifecycle

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        if (last := await self.async_get_last_state()) is not None:
            target = last.attributes.get(ATTR_TEMPERATURE)
            if isinstance(target, (int, float)) and MIN_TEMP <= target <= MAX_TEMP:
                self._target = int(target)
        if (extra := await self.async_get_last_extra_data()) is not None:
            restore = extra.as_dict().get("restore")
            if isinstance(restore, list) and len(restore) == 2:
                self._restore = (int(restore[0]), int(restore[1]))
                self._recovering = True
                self._try_recover()

    async def async_will_remove_from_hass(self) -> None:
        self._cancel_timer()
        await super().async_will_remove_from_hass()

    @property
    def extra_restore_state_data(self) -> ExtraStoredData:
        return RestoredExtraData({"restore": list(self._restore) if self._restore else None})

    # ------------------------------------------------------------------ state

    @property
    def _device(self):
        return self.coordinator.device

    @property
    def available(self) -> bool:
        device = self._device
        return bool(
            self.coordinator.connected and device
            and {CMD_BOIL, CMD_STOP, CMD_KEEP_WARM} <= device.remote_commands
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
        return STATE_ELECTRIC if self._mode else STATE_OFF

    # --------------------------------------------------------------- commands

    async def async_set_temperature(self, **kwargs: Any) -> None:
        target = kwargs.get(ATTR_TEMPERATURE)
        if target is None:
            return
        self._target = int(round(target))
        self.async_write_ha_state()
        if self._mode is None:
            # Setting a temperature starts the run: Siri's "heat the kettle to
            # 50 degrees" only sets the target, and HomeKit keeps on/off apart.
            await self.async_turn_on()
            return
        temp = self.current_temperature
        if self._mode == MODE_HEAT and (temp is None or temp < self._target):
            # The kettle is heating to the old target: start over at the new one.
            await self._end("new target", stop=True)
            await self.async_turn_on()
        elif self._mode == MODE_COOL and temp is not None and temp < self._target:
            await self.async_turn_on()     # now below the target: heat instead
        else:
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
            # Already there or hotter: nothing to heat.
            self._mode = MODE_COOL if temp > self._target else None
            self.async_write_ha_state()
            return
        if self._mode == MODE_HEAT:
            return
        device = self._device
        if not self.coordinator.connected or device is None:
            raise HomeAssistantError("The kettle is not connected")
        try:
            restore = await device.start_heat(self._target)
        except ButtonError as err:
            raise HomeAssistantError(str(err)) from err
        except Exception as err:  # noqa: BLE001 - BLE write failed
            raise HomeAssistantError(f"Could not reach the kettle: {err}") from err
        if restore is not None:
            self._restore = restore
        self._mode = MODE_HEAT
        self._started_at = time.monotonic()
        self._seen_running = False
        self.async_write_ha_state()
        # Re-check after the grace period even if the kettle reports nothing new.
        self._cancel_timer()
        self._cancel_grace = async_call_later(
            self.hass, START_GRACE_S + 0.5, self._grace_elapsed)
        self._cancel_limit = async_call_later(self.hass, MAX_RUN_S, self._limit_elapsed)
        self._check_progress()

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self._mode == MODE_HEAT:
            await self._end("turned off", stop=True)
        else:
            self._set_off()

    # ---------------------------------------------------------------- progress

    @callback
    def _handle_coordinator_update(self) -> None:
        if self._recovering:
            self._try_recover()
        elif self._mode:
            self._check_progress()
        super()._handle_coordinator_update()

    @callback
    def _grace_elapsed(self, _now) -> None:
        self._cancel_grace = None
        if self._mode == MODE_HEAT:
            self._check_progress()

    @callback
    def _limit_elapsed(self, _now) -> None:
        self._cancel_limit = None
        if self._mode == MODE_HEAT:
            _LOGGER.warning(
                "Heat to %s °C did not reach the target in %d minutes (water at %s °C): stopped",
                self._target, MAX_RUN_S // 60, self.current_temperature)
            self._end_soon("time limit", stop=True)

    @callback
    def _check_progress(self) -> None:
        status = self.coordinator.status
        if status is None or self._ending:
            return
        temp = status.current_temperature
        if self._mode == MODE_COOL:
            if temp is not None and temp <= self._target:
                self._set_off()
            return
        if status.error_code:
            self._end_soon("kettle fault", stop=False)
            return
        running = status.status_code != STATUS_IDLE
        if running:
            self._seen_running = True
        if self._target < BOIL_TEMP and temp is not None and temp >= self._target:
            self._end_soon(f"reached {temp} °C", stop=running)
        elif self._seen_running and not running:
            # Boil done, lifted off the base, or stopped on the kettle.
            self._end_soon("kettle stopped", stop=False)
        elif not self._seen_running and time.monotonic() - self._started_at > START_GRACE_S:
            self._end_soon("kettle did not start", stop=False)

    @callback
    def _end_soon(self, why: str, stop: bool) -> None:
        self._set_off()
        self.hass.async_create_task(self._end(why, stop))

    async def _end(self, why: str, stop: bool) -> None:
        """Stop the kettle if asked and put the preset back; ends Off."""
        self._set_off()
        if self._ending:
            return
        self._ending = True
        restore, self._restore = self._restore, None
        _LOGGER.debug("Heat to %s °C ends: %s", self._target, why)
        try:
            if not await self._device.finish_heat(restore, stop=stop):
                _LOGGER.warning("Heat to %s °C (%s): the kettle did not stop", self._target, why)
        except Exception as err:  # noqa: BLE001 - try again at the next connection
            _LOGGER.warning("Heat to %s °C (%s): could not finish: %s", self._target, why, err)
            if restore is not None and self._restore is None:
                self._restore = restore
                self._recovering = True
        finally:
            self._ending = False
            self.async_write_ha_state()

    @callback
    def _try_recover(self) -> None:
        """After a restart: a keep-warm run of ours may still change a preset."""
        device = self._device
        status = self.coordinator.status
        if not (self.coordinator.connected and device and status and status.status_code is not None):
            return
        self._recovering = False
        # The run is still going if the kettle keeps warm; anything else was
        # started on the kettle since, so leave it running.
        stop = status.status_code in STATUS_KEEP_WARM_CYCLE
        self.hass.async_create_task(self._end("restart", stop=stop))

    @callback
    def _set_off(self) -> None:
        self._cancel_timer()
        if self._mode is not None:
            self._mode = None
            self.async_write_ha_state()

    def _cancel_timer(self) -> None:
        for name in ("_cancel_grace", "_cancel_limit"):
            if (cancel := getattr(self, name)) is not None:
                cancel()
                setattr(self, name, None)
