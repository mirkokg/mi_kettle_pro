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
from . import wifi_entities
from .entity import MiKettleProEntity
from .kettle_wifi import WifiKettleCoordinator
from .kettle_base import CAP_ERROR

_HEATING = {"heating", "boiling"}
_KEEPING_WARM = "keeping_warm"
_COOLING_DOWN = "cooling_down"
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
    coordinator = hass.data[DOMAIN][entry.entry_id]
    if isinstance(coordinator, WifiKettleCoordinator):
        async_add_entities(wifi_entities.events(coordinator))
        return
    entities: list[EventEntity] = [
        MiKettleProHeatingCycleEvent(coordinator),
        MiKettleProConnectionEvent(coordinator),
    ]
    if CAP_ERROR in coordinator.capabilities:
        entities.append(MiKettleProFaultEvent(coordinator))
    async_add_entities(entities)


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
        # Action names are the same for every kettle family; raw codes are not.
        code, temp = status.action, status.current_temperature or 0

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


EVENT_CONNECTED = "connected"
EVENT_DISCONNECTED = "disconnected"


class MiKettleProConnectionEvent(MiKettleProEntity, EventEntity):
    """connected / disconnected transitions of the BLE link (with login).

    It does not tell a lifted kettle from a power cut, range or another
    client. The Connected binary sensor holds the same information as a state.
    """

    _attr_translation_key = "connection"
    _attr_event_types = [EVENT_CONNECTED, EVENT_DISCONNECTED]

    def __init__(self, coordinator: MiKettleProCoordinator) -> None:
        super().__init__(coordinator)
        self._was_connected: bool | None = None

    @property
    def unique_id(self):
        return f"{self._mac}_connection"

    @property
    def available(self) -> bool:
        return True

    @callback
    def _handle_coordinator_update(self) -> None:
        now = self.coordinator.connected
        if self._was_connected is not None and now != self._was_connected:
            self._trigger_event(EVENT_CONNECTED if now else EVENT_DISCONNECTED)
        self._was_connected = now
        self.async_write_ha_state()


EVENT_FAULT = "fault"
EVENT_FAULT_CLEARED = "fault_cleared"


class MiKettleProFaultEvent(MiKettleProEntity, EventEntity):
    """fault / fault_cleared transitions of the AA02 error field (byte 3).

    It fires only on a change seen during a connection. A fault already
    present in the first status after (re)connect does not fire. The Fault
    sensor shows it.
    """

    _attr_translation_key = "fault"
    _attr_event_types = [EVENT_FAULT, EVENT_FAULT_CLEARED]

    def __init__(self, coordinator: MiKettleProCoordinator) -> None:
        super().__init__(coordinator)
        self._prev_error: int | None = None

    @property
    def unique_id(self):
        return f"{self._mac}_fault"

    @property
    def available(self) -> bool:
        return True

    @callback
    def _handle_coordinator_update(self) -> None:
        status = self.coordinator.status
        if not self.coordinator.connected or status is None:
            self._prev_error = None
            return
        code = status.error_code
        if self._prev_error is not None and code != self._prev_error:
            attrs = {
                "error": status.error,
                "raw_code": code,
                "temperature": status.current_temperature,
            }
            self._trigger_event(EVENT_FAULT if code else EVENT_FAULT_CLEARED, attrs)
        self._prev_error = code
        self.async_write_ha_state()
