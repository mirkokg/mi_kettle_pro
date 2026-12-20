"""Services for the Wi-Fi kettles: edit custom modes, knob presets and drink reminders."""
from __future__ import annotations

import voluptuous as vol

from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import device_registry as dr

from .const import DOMAIN
from .kettle_wifi import (
    BOIL_TEMPERATURE,
    HEAT_MAX,
    HEAT_MIN,
    Program,
    WifiKettleCoordinator,
)

ATTR_DEVICE = "device_id"
_HOURS = vol.All(vol.Coerce(float), vol.Range(min=1, max=24))
_TEMP = vol.All(vol.Coerce(int), vol.Range(min=HEAT_MIN, max=HEAT_MAX))
_BASE = {vol.Required(ATTR_DEVICE): cv.string}

SCHEMAS = {
    "save_mode": vol.Schema({
        **_BASE,
        vol.Required("name"): cv.string,
        vol.Optional("boil", default=False): cv.boolean,
        vol.Optional("temperature", default=HEAT_MAX): _TEMP,
        vol.Optional("keep_warm", default=False): cv.boolean,
        vol.Optional("keep_warm_temperature", default=45): _TEMP,
        vol.Optional("keep_warm_hours", default=12): _HOURS,
    }),
    "delete_mode": vol.Schema({**_BASE, vol.Required("name"): cv.string}),
    "set_knob_preset": vol.Schema({
        **_BASE,
        vol.Required("slot"): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
        vol.Required("name"): cv.string,
        vol.Optional("boil_first", default=False): cv.boolean,
        vol.Required("temperature"): _TEMP,
        vol.Optional("keep_warm_hours", default=12): _HOURS,
    }),
    "delete_knob_preset": vol.Schema({
        **_BASE, vol.Required("slot"): vol.All(vol.Coerce(int), vol.Range(min=1, max=6)),
    }),
    "set_drink_reminder": vol.Schema({
        **_BASE,
        vol.Required("slot"): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
        vol.Required("start"): cv.string,
        vol.Required("end"): cv.string,
        vol.Optional("interval", default=60): vol.All(vol.Coerce(int), vol.Range(min=15, max=240)),
        vol.Optional("enabled", default=True): cv.boolean,
    }),
    "delete_drink_reminder": vol.Schema({
        **_BASE, vol.Required("slot"): vol.All(vol.Coerce(int), vol.Range(min=1, max=5)),
    }),
}


def _coordinator(hass: HomeAssistant, device_id: str) -> WifiKettleCoordinator:
    device = dr.async_get(hass).async_get(device_id)
    for entry_id in device.config_entries if device else ():
        found = hass.data.get(DOMAIN, {}).get(entry_id)
        if isinstance(found, WifiKettleCoordinator):
            return found
    raise ServiceValidationError("Choose a Wi-Fi kettle")


async def _handle(call: ServiceCall) -> None:
    c = _coordinator(call.hass, call.data[ATTR_DEVICE])
    d = call.data
    match call.service:
        case "save_mode":
            await c.async_save_custom_mode(Program(
                BOIL_TEMPERATURE if d["boil"] else d["temperature"],
                d["keep_warm"],
                d["keep_warm_temperature"],
                round(d["keep_warm_hours"] * 60),
                d["name"].strip(),
            ))
        case "delete_mode":
            await c.async_delete_custom_mode(d["name"])
        case "set_knob_preset":
            await c.async_set_knob_preset(
                d["slot"], d["name"], d["boil_first"], d["temperature"],
                round(d["keep_warm_hours"] * 60),
            )
        case "delete_knob_preset":
            await c.async_delete_knob_preset(d["slot"])
        case "set_drink_reminder":
            await c.async_set_drink_reminder(
                d["slot"], d["start"], d["end"], d["interval"], d["enabled"]
            )
        case "delete_drink_reminder":
            await c.async_delete_drink_reminder(d["slot"])


def async_register(hass: HomeAssistant) -> None:
    for name, schema in SCHEMAS.items():
        if not hass.services.has_service(DOMAIN, name):
            hass.services.async_register(DOMAIN, name, _handle, schema=schema)
