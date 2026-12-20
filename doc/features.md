# Features per model

Which entities, settings, actions and events each kettle gets. The integration creates only what a kettle supports, so the list depends on the model. See [models.md](models.md) for the protocols behind each family.

| Column | Models | Connection | Status |
|---|---|---|---|
| **Gen 0** | `yunmi.kettle.v1`, `v2`, `v3`, `v5` (Mi Kettle), `v6`, `v7` (Viomi) | Bluetooth | beta |
| **Pro gen 1** | `yunmi.kettle.v9`, `v10`, `v11`, `v12` (Mi Smart Kettle Pro) | Bluetooth | stable |
| **Pro gen 2** | `yunmi.kettle.v13`, `v14`, `v15`, `v16` (Mi Smart Kettle Pro) | Bluetooth | beta |
| **2 Pro (v19)** | `yunmi.kettle.v19` (Mi Smart Kettle 2 Pro) | Wi-Fi | beta |
| **2 Pro (v20/v21)** | `xiaomi.kettle.v20`, `v21` (Xiaomi Smart Kettle 2 Pro) | Wi-Fi | beta |
| **3 Pro** | `xiaomi.kettle.ym3pro` (Mijia Constant Temperature Kettle 3 Pro) | Wi-Fi | beta |

✓ = supported, – = not available on that model.

## Sensors

| Sensor | Gen 0 | Pro gen 1 | Pro gen 2 | 2 Pro (v19) | 2 Pro (v20/v21) | 3 Pro |
|---|---|---|---|---|---|---|
| Status | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Current temperature | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Fault | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Keep-warm elapsed | ✓ | ✓ | ✓ | – | – | – |
| Warming time | – | – | – | ✓ | ✓ | ✓ |
| Target temperature | – | – | – | ✓ | ✓ | ✓ |
| Program (what is running) | – | – | – | ✓ | ✓ | ✓ |
| Lifted (binary sensor) | – | – | – | ✓ | ✓ | ✓ |
| Active preset | – | ✓ | ✓ | – | – | – |
| Cycle complete | ✓ | ✓ | – | – | – | – |
| Memory | ✓ | ✓ | ✓ | – | – | – |
| Warm mode (raw) | – | ✓ | – | – | – | – |
| Knob presets | – | – | – | ✓ | ✓ | ✓ |
| Drink reminders | – | – | – | ✓ | ✓ | ✓ |
| Firmware version | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Signal strength | ✓ | ✓ | ✓ | ✓ (Wi-Fi) | ✓ (Wi-Fi) | ✓ (Wi-Fi) |
| Connected (binary sensor) | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |

## Settings

| Setting | Gen 0 | Pro gen 1 | Pro gen 2 | 2 Pro (v19) | 2 Pro (v20/v21) | 3 Pro |
|---|---|---|---|---|---|---|
| Five presets: temperature and keep-warm time | – | ✓ (1–24 h) | ✓ (1–12 h) | – | – | – |
| Active preset | – | ✓ | ✓ | – | – | – |
| Keep-warm temperature, time and mode | ✓ | – | – | – | – | – |
| Heat preset: temperature, keep warm afterwards, keep-warm temperature and time | – | – | – | ✓ | ✓ | ✓ |
| Boil preset: keep warm afterwards, keep-warm temperature and time | – | – | – | ✓ | ✓ | – (uses the Heat preset) |
| Automatic heat preservation after boiling | – | ✓ | ✓ | – | – | – |
| Remember after lifting | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Re-boil before keep warm | – | ✓ | – | – | – | – |
| Do not boil again | ✓ | – | – | – | – | – |
| Boiling reminder, keep-warm reminder | – | – | – | ✓ | ✓ | ✓ |
| Do not disturb | – | – | – | ✓ | ✓ | ✓ |
| Knob uses presets | – | – | – | ✓ | ✓ | – |
| Power | – | – | – | – | ✓ | ✓ |

## Actions

| Action | Gen 0 | Pro gen 1 | Pro gen 2 | 2 Pro (v19) | 2 Pro (v20/v21) | 3 Pro |
|---|---|---|---|---|---|---|
| Boil button | – | patched firmware | – | ✓ | ✓ | ✓ |
| Keep warm button | – | patched firmware | – | – | – | – |
| Heat button | – | – | – | ✓ | ✓ | ✓ |
| Stop button | – | – | – | ✓ | ✓ | ✓ |
| Mode select (start Boil, Heat or a custom mode; Off stops) | – | – | – | ✓ | ✓ | ✓ |
| Custom modes: `save_mode`, `delete_mode` (up to 6) | – | – | – | ✓ | ✓ | ✓ |
| Knob presets: `set_knob_preset`, `delete_knob_preset` (up to 6) | – | – | – | ✓ | ✓ | ✓ |
| Drink reminders: `set_drink_reminder`, `delete_drink_reminder` (up to 5) | – | – | – | ✓ | ✓ | ✓ |

The Bluetooth kettles have no command that starts or stops heating; the Boil and Keep warm buttons need the [patched firmware](patched-firmware-buttons.md). The Wi-Fi kettles start and stop with their stock firmware.

## Events

| Event entity | Gen 0 | Pro gen 1 | Pro gen 2 | 2 Pro (v19) | 2 Pro (v20/v21) | 3 Pro |
|---|---|---|---|---|---|---|
| Heating cycle: `heating_started`, `boil_finished`, `target_reached`, `stopped` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Heating cycle: `keep_warm_finished` | – | – | – | ✓ | ✓ | ✓ |
| Fault: `fault`, `fault_cleared` | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Connection: `connected`, `disconnected` | ✓ | ✓ | ✓ | – | – | – |

All events are worked out from status changes. The Wi-Fi kettles send their own events only to the Xiaomi cloud; the integration doesn't use the cloud. See [events.md](events.md).
