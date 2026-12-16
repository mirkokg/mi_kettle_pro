"""Event platform for Mi Kettle Pro — fires when a heating cycle ends.

Derived purely from AA02 status transitions (no extra BLE traffic). A cycle
"ends" when the status leaves heating/boiling (codes 1/2):

* boil_finished  — water reached a boil (>= BOIL_TEMP_C), or the kettle went
                   straight to cooling-down, which only happens after a boil.
* target_reached — heated to a lower keep-warm target and is now keeping warm.
* stopped        — heating ended below the boil point without reaching
                   keep-warm (e.g. cancelled with the button).

It also fires heating_started when the status enters heating/boiling.

A lost connection resets the tracking. The board is powered by the base, so
lifting the kettle drops the link, and a stale "heating" must not turn into a
late "stopped" after reconnect.

Useful for a silent phone notification instead of the kettle's beep.
"""
from __future__ import annotations

from homeassistant.components.event import EventEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import MiKettleProCoordinator
from .entity import MiKettleProEntity

_HEATING = {1, 2}        # heating, boiling
_KEEPING_WARM = 3
_COOLING_DOWN = 4
BOIL_TEMP_C = 95         # firmware auto-stop is 99–100 °C; margin for sensor lag

EVENT_BOIL_FINISHED = "boil_finished"
EVENT_TARGET_REACHED = "target_reached"
EVENT_STOPPED = "stopped"
EVENT_HEATING_STARTED = "heating_started"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: MiKettleProCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities([MiKettleProHeatingCycleEvent(coordinator)])


class MiKettleProHeatingCycleEvent(MiKettleProEntity, EventEntity):
    _attr_translation_key = "heating_cycle"
    _attr_event_types = [
        EVENT_HEATING_STARTED,
        EVENT_BOIL_FINISHED,
        EVENT_TARGET_REACHED,
        EVENT_STOPPED,
    ]

    def __init__(self, coordinator: MiKettleProCoordinator) -> None:
        super().__init__(coordinator)
        self._prev_code: int | None = None
        self._peak_temp: int = 0

    @property
    def unique_id(self):
        return f"{self._mac}_heating_cycle"

    @property
    def available(self) -> bool:
        # An event entity keeps its last event while the kettle is off/lifted.
        return True

    @callback
    def _handle_coordinator_update(self) -> None:
        status = self.coordinator.status
        if not self.coordinator.connected or status is None:
            # Forget the cycle: the first status after reconnect is a new baseline.
            self._prev_code = None
            self._peak_temp = 0
            return
        code, temp = status.status_code, status.current_temperature

        if code in _HEATING:
            if self._prev_code not in _HEATING:
                self._peak_temp = temp
                if self._prev_code is not None:
                    self._trigger_event(EVENT_HEATING_STARTED, {"temperature": temp})
            self._peak_temp = max(self._peak_temp, temp)
        elif self._prev_code in _HEATING:
            peak = max(self._peak_temp, temp)
            if code == _COOLING_DOWN or peak >= BOIL_TEMP_C:
                event = EVENT_BOIL_FINISHED
            elif code == _KEEPING_WARM:
                event = EVENT_TARGET_REACHED
            else:
                event = EVENT_STOPPED
            self._trigger_event(event, {"temperature": temp, "peak_temperature": peak})
            self._peak_temp = 0

        self._prev_code = code
        self.async_write_ha_state()
