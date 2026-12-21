"""Boil and Keep warm buttons for kettles running the patched firmware.

Only for the Mi Smart Kettle Pro v9-v12 running the patched firmware (see
doc/patched-firmware-buttons.md). Stock firmware has no Bluetooth command that
starts or stops heating, so the buttons are unavailable there.

How the patched firmware is driven: it watches the warmMode byte (AA01 byte 1).
A write with a tag in the upper bits makes it press a kettle button internally,
and it strips the tag again before the setting is saved:

    0xA0 | warmMode   boil       acts only when the kettle is idle
    0xB0 | warmMode   stop       acts while boiling or in any keep-warm phase
    0xC0 | warmMode   keep warm  acts only when idle, at the preset in byte 0

The two buttons act like the kettle's own buttons, except that each one
switches over from the other mode instead of only stopping it. The kettle only
reports a remapped status, so the choice is made from that (status codes as in
const.MI_ACTION_MAP):

    Boil       idle                          -> boil
               heating (a boil)              -> stop
               boiling / cooling down /
               keeping warm (keep-warm cycle) -> stop, then boil
    Keep warm  idle                          -> keep warm at the active preset
               keep-warm cycle               -> stop (keep warm off)
               heating (a boil)              -> stop, then keep warm

On the kettle itself, boil stops keep warm, and keep warm during a boil does
nothing. Pressing keep warm again within 2 s steps to the next preset on the
kettle; that is not copied: choose the preset with the preset select instead.

This module has no Home Assistant imports, so the logic can be tested alone.
"""
from __future__ import annotations

from typing import Final

BUTTON_BOIL: Final = "boil"
BUTTON_KEEP_WARM: Final = "keep_warm"

CMD_BOIL: Final = "boil"
CMD_STOP: Final = "stop"
CMD_KEEP_WARM: Final = "keep_warm"

TAGS: Final = {CMD_BOIL: 0xA0, CMD_STOP: 0xB0, CMD_KEEP_WARM: 0xC0}

# 2A28 version string of each patched firmware -> commands it understands.
# Anything else (stock "4.1.0_0003" included) gets no commands: stock firmware
# would store a tagged byte as the warmMode setting.
FIRMWARE_COMMANDS: Final = {
    "4.1.0_P003": frozenset({CMD_BOIL}),
    "4.1.0_P004": frozenset({CMD_BOIL, CMD_STOP, CMD_KEEP_WARM}),
}

# After a keep-warm start the kettle spends ~2 s choosing the temperature and
# keeps reporting its previous status (idle). Treat that window as "running".
SELECTION_WINDOW_S: Final = 3.0
# How long to wait for the kettle to report idle between stop and the next mode.
STOP_TIMEOUT_S: Final = 5.0
# Pause after a stop before the next command. The firmware drops a command that
# arrives while the previous one is still pending, and right after a keep-warm
# start the status is already idle, so it can't confirm the stop.
STOP_GAP_S: Final = 0.5
# How long a press waits for the status to show its effect, so a quick second
# press sees the new state. Not an error if it doesn't (e.g. the kettle ignored it).
SETTLE_TIMEOUT_S: Final = 2.0

# Highest one-time heat target done with keep warm (water_heater.py); 100 boils.
# Above the app's 90 this is experimental: the firmware takes the value, but how
# keep warm behaves that close to boiling is not verified on a kettle yet.
KEEP_WARM_HEAT_MAX: Final = 99

STATUS_IDLE: Final = 0
STATUS_HEATING: Final = 1            # a boil
STATUS_KEEP_WARM_CYCLE: Final = frozenset({2, 3, 4})  # boiling, keeping warm, cooling down
STATUS_FAULT: Final = 5


class ButtonError(Exception):
    """A button press the kettle can't carry out; the message is for the user."""


def supported_commands(sw_version: str | None) -> frozenset[str]:
    return FIRMWARE_COMMANDS.get((sw_version or "").strip(), frozenset())


def tagged_write(cmd: str, gear: int, warm_mode: int) -> bytes:
    """AA01 payload: the active preset unchanged, the command tag on warmMode."""
    return bytes([gear & 0xFF, TAGS[cmd] | (warm_mode & 0x03)])


def _check(status_code: int | None, error_code: int | None) -> None:
    if status_code is None:
        raise ButtonError("No status from the kettle yet")
    if status_code == STATUS_FAULT or error_code:
        raise ButtonError("The kettle reports a fault; the button does nothing until it is cleared")
    if status_code not in (STATUS_IDLE, STATUS_HEATING) and status_code not in STATUS_KEEP_WARM_CYCLE:
        raise ButtonError(f"Unknown kettle status {status_code}")


def plan_boil(status_code: int | None, error_code: int | None, selecting: bool) -> list[str]:
    """Commands for one press of Boil. ``selecting``: a keep-warm start is
    less than SELECTION_WINDOW_S old and the status still shows idle."""
    _check(status_code, error_code)
    if status_code == STATUS_IDLE and not selecting:
        return [CMD_BOIL]
    if status_code == STATUS_HEATING:
        return [CMD_STOP]
    # Keep warm is running (or just starting): switch to boiling.
    return [CMD_STOP, CMD_BOIL]


def plan_keep_warm(status_code: int | None, error_code: int | None, selecting: bool) -> list[str]:
    """Commands for one press of Keep warm (same ``selecting`` as plan_boil)."""
    _check(status_code, error_code)
    if status_code == STATUS_IDLE:
        # A second press while the kettle is choosing the temperature steps the
        # preset on the kettle; that is left to the preset select.
        return [] if selecting else [CMD_KEEP_WARM]
    if status_code in STATUS_KEEP_WARM_CYCLE:
        return [CMD_STOP]
    return [CMD_STOP, CMD_KEEP_WARM]   # during a boil: switch to keep warm


def plan_heat(status_code: int | None, error_code: int | None, selecting: bool) -> list[str]:
    """Commands to start a one-time heat (water_heater.py): always a boil, which
    Home Assistant stops at the target temperature. Unlike the Boil button this
    never stops a boil that is already running."""
    _check(status_code, error_code)
    if status_code == STATUS_HEATING:
        return []
    if status_code == STATUS_IDLE and not selecting:
        return [CMD_BOIL]
    return [CMD_STOP, CMD_BOIL]   # keep warm running (or just starting): switch to boiling
