from typing import Final
from homeassistant.const import UnitOfTemperature

DOMAIN: Final = "mi_kettle_pro"

CONF_MAC: Final = "mac"
CONF_DEVICE_TOKEN: Final = "device_token"
CONF_DEVICE_NAME: Final = "device_name"
CONF_POLL_INTERVAL: Final = "poll_interval"
CONF_TEMPERATURE_UNIT: Final = "temperature_unit"
CONF_HEAT_TEMPERATURE: Final = "heat_temperature"
CONF_WARM_TEMPERATURE: Final = "warm_temperature"
CONF_DEVICE_MODEL: Final = "device_model"
CONNECTION_TYPE: Final = "connection_type"

DEFAULT_POLL_INTERVAL: Final = 30
DEFAULT_TEMPERATURE_UNIT: Final = UnitOfTemperature.CELSIUS
DEFAULT_DEVICE_MODEL: Final = ""
DEFAULT_DEVICE_NAME: Final = "Mi Kettle Pro"

TEMPERATURE_UNITS: Final = [
    UnitOfTemperature.CELSIUS,
    UnitOfTemperature.FAHRENHEIT
]

CAPABILITIES: Final = {
    "status": True,
    "current_temperature": True,
    "heat_temperature": True,
    "warm_temperature": True,
    "auto_keep_warm": True,
    "controllable": True
}

SERVICE_AUTH: Final = "0000fe95-0000-1000-8000-00805f9b34fb"
SERVICE_BIZ: Final = "01344736-0000-1000-8000-262837236156"

UUID_AUTH_INIT: Final = "00000010-0000-1000-8000-00805f9b34fb"
UUID_AUTH: Final = "00000019-0000-1000-8000-00805f9b34fb"
# Data service (01344736-...-6156) characteristics — see docs/07-ble-control-surface.md
UUID_WARM_SETTING_1: Final = "0000aa01-0000-1000-8000-00805f9b34fb"  # AA01 WRITE [gear, warmMode]
UUID_WARM_STATUS: Final = "0000aa02-0000-1000-8000-00805f9b34fb"     # AA02 NOTIFY 11-byte status
UUID_READ_MODE_CONFIG: Final = "0000aa03-0000-1000-8000-00805f9b34fb"  # AA03 NOTIFY/READ 10-byte gear table
UUID_WRITE_MODE_CONFIG: Final = "0000aa04-0000-1000-8000-00805f9b34fb"  # AA04 WRITE 10-byte gear table
UUID_WARM_SETTING_2: Final = "0000aa05-0000-1000-8000-00805f9b34fb"  # AA05 WRITE [memory, reboil]
UUID_VERSION: Final = "00002a28-0000-1000-8000-00805f9b34fb"         # 180A/2A28 Software Revision (ASCII)

# Standard GAP (1800) / Device Information Service (180A) read-only identity
# characteristics. Not all are guaranteed present — read each defensively.
UUID_GAP_DEVICE_NAME: Final = "00002a00-0000-1000-8000-00805f9b34fb"
UUID_DIS_MODEL: Final = "00002a24-0000-1000-8000-00805f9b34fb"        # Model Number
UUID_DIS_SERIAL: Final = "00002a25-0000-1000-8000-00805f9b34fb"       # Serial Number
UUID_DIS_FW_REV: Final = "00002a26-0000-1000-8000-00805f9b34fb"       # Firmware Revision
UUID_DIS_HW_REV: Final = "00002a27-0000-1000-8000-00805f9b34fb"       # Hardware Revision
UUID_DIS_MANUFACTURER: Final = "00002a29-0000-1000-8000-00805f9b34fb"  # Manufacturer Name

# key -> UUID, probed at connect to populate HA device_info.
DEVICE_INFO_CHARS: Final = {
    "manufacturer": UUID_DIS_MANUFACTURER,
    "model": UUID_DIS_MODEL,
    "serial": UUID_DIS_SERIAL,
    "hw": UUID_DIS_HW_REV,
    "fw": UUID_DIS_FW_REV,
    "sw": UUID_VERSION,
    "name": UUID_GAP_DEVICE_NAME,
}

OP_AUTH_INIT_1: Final = bytes.fromhex("a4")
OP_AUTH_INIT_2: Final = bytes.fromhex("24000000")
OP_PREPARE_RAND: Final = bytes.fromhex("0000000b0100")
OP_PREPARE_TOKEN: Final = bytes.fromhex("0000000a0200")
OP_SUCCESS: Final = bytes.fromhex("21000000")
OP_ALREADY_LOGIN: Final = bytes.fromhex("e2000000")
OP_DEV_PREPARE_RAND: Final = bytes.fromhex("0000000d0100")
OP_DEV_PREPARE_TOKEN: Final = bytes.fromhex("0000000c0200")
ACK_READY: Final = bytes.fromhex("00000101")
ACK_SUCCESS: Final = bytes.fromhex("00000100")

# AA02 byte 0 -> status (remap of internal fsm_state). docs/07 §7.6
MI_ACTION_MAP: Final = {
    0: "idle",
    1: "heating",
    2: "boiling",
    3: "keeping_warm",
    4: "cooling_down",
    5: "sensor_fault",
}

# AA02 byte 3 -> error/fault. docs/07 §7.5.1
MI_ERROR_MAP: Final = {
    0: "none",
    1: "heating",
    2: "sensor",
    4: "dry_boil",
}

# AA02 byte 6 -> warmMode. Field is firmware-confirmed writable (AA01 byte1);
# the behavioural labels are INFERRED (see docs/07 §7.4) and may need on-device
# confirmation. Values 0/1/2 are the normal range (stored unclamped).
WARM_MODE_MAP: Final = {
    0: "boil_then_warm",
    1: "heat_to_warm",
    2: "keep_warm_only",
}
WARM_MODE_REVERSE: Final = {v: k for k, v in WARM_MODE_MAP.items()}

# Kept for backwards compat with existing sensor code; now describes warmMode.
CUSTOME_MODE_ACTION_MAP: Final = {
    0: "boil_then_warm",
    1: "heat_to_warm",
    3: "keeping_warm",
    4: "heating",
}

MI_BOOL_MAP: Final = {
    0: "no",
    1: "yes"
}

DEFAULT_HEAT_TEMPERATURE: Final = 90
MIN_HEAT_TEMPERATURE: Final = 50
MAX_HEAT_TEMPERATURE: Final = 98

DEFAULT_WARM_TEMPERATURE: Final = 20
MIN_WARM_TEMPERATURE: Final = 10
MAX_WARM_TEMPERATURE: Final = 90

AVAIL_EVENT = f"{DOMAIN}_availability_changed"
AVAIL_EVENT_KEY_ENTRY_ID = "entry_id"
AVAIL_EVENT_KEY_AVAIL = "available"
AVAIL_EVENT_KEY_IS_LOGIN = "is_login"
AVAIL_EVENT_KEY_IS_CONTROL = "is_control"

WARM_INDEX = 3
HEAT_INDEX = 4
MODE_LENGTH = 4

WARM_KEEP_DURATION = 24
HEAT_MAINTENANCE_DURATION = 2

# --- Preset table (AA04/AA03): 5 x (temperature °C, keep-warm hours x2) ---
PRESET_COUNT: Final = 5
PRESET_CONFIG_LEN: Final = 10          # 5 presets * 2 bytes
MIN_PRESET_TEMP: Final = 40            # firmware does NOT validate; clamp host-side
MAX_PRESET_TEMP: Final = 90            # Mi Home app range (10115.js minValue 40, maxValue 90)
PRESET_TEMP_STEP: Final = 1            # 1° steps — firmware accepts any value (app uses 5° UI steps)
MIN_PRESET_HOURS: Final = 1             # max is per driver: KettleDevice.preset_hours_max
DURATION_UNITS_PER_HOUR: Final = 2     # AA04 stores hours * 2

# Reconnect backoff (seconds) — long enough for the kettle's post-drop
# "ghost session" to clear before re-auth (see OTA notes).
RECONNECT_BACKOFF: Final = [5, 10, 20, 30, 30]
