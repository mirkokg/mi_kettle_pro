# Mi Kettle Pro - Home Assistant integration for remote control of the Xiaomi Mi Smart Kettle Pro
![Product](https://raw.githubusercontent.com/mirkokg/mi_kettle_pro/main/pictures/mi_kettle_pro.png)

This project adds Xiaomi's Bluetooth kettles to Home Assistant: the Mi Smart Kettle Pro and, since 0.9.0, the older Mi Smart Kettle and Viomi Smart Kettle. It connects directly to the kettle over Bluetooth, with no cloud. Since 0.11.0 it also controls the Wi-Fi kettles (Smart Kettle 2 Pro and Kettle 3 Pro, beta) over your local network. If your kettle is still your faithful companion today, please give it a try!

## Functionality
- Monitor water temperature, kettle status and faults (live BLE notifications)
- Mi Smart Kettle Pro: edit the five keep-warm presets (temperature in 1 °C steps, where the Xiaomi Home app only offers 5 °C steps; duration up to 24 h on v9–v12, where the app stops at 12 h) and pick the active one; toggle keep warm after boiling and remember after lifting
- Mi Smart Kettle / Viomi Smart Kettle: keep-warm temperature, time and mode, "Do not boil again", "Extended warm up"
- Events for automations: heating started/finished, connection changes, faults ([doc/events.md](doc/events.md))
- Dashboard card styled after the Xiaomi Home app, with the screen of your kettle model
- Wi-Fi kettles (beta): start Boil, Heat or your own modes and stop them, edit the heat and boil settings, the custom modes, the knob presets and the drink reminders ([doc/features.md](doc/features.md))

None of the Bluetooth kettles has a Bluetooth command to start heating. Boiling is started with the kettle's button. Exception: a Mi Smart Kettle Pro (v12) running the patched firmware gets **Boil** and **Keep warm** buttons ([doc/patched-firmware-buttons.md](doc/patched-firmware-buttons.md)). The Wi-Fi kettles can be started and stopped from Home Assistant.

What each model offers (sensors, settings, actions, events): [doc/features.md](doc/features.md).

## Supported Models

Xiaomi sold three generations of Bluetooth kettles, each with its own protocol, and later Wi-Fi kettles. All are supported; the newer and older Bluetooth kettles as **beta** since 0.9.0, the Wi-Fi kettles as **beta** since 0.11.0. The kettles of one family look the same, so check the **model ID**.

| Protocol | Model IDs | Product | Works |
|---|---|---|---|
| **Bluetooth, Standard Auth + `AA0x` service** | [`yunmi.kettle.v12`](https://home.miot-spec.com/p/yunmi.kettle.v12) | Mi Smart Kettle Pro, global (MJHWSH02YM) — Telink TLSR8269 | **Yes**, tested |
| | [`yunmi.kettle.v9`](https://home.miot-spec.com/p/yunmi.kettle.v9) | Mi Smart Kettle Pro, China — Telink TLSR8269 | **Yes**: same firmware family and identical Mi Home plugin |
| | [`yunmi.kettle.v10`](https://home.miot-spec.com/p/yunmi.kettle.v10) | Mi Smart Kettle Pro, Hong Kong — Telink TLSR8269 | **Yes**: same firmware (4.1.0_0003) and identical Mi Home plugin |
| | [`yunmi.kettle.v11`](https://home.miot-spec.com/p/yunmi.kettle.v11) | Mi Smart Kettle Pro, Korea — Telink TLSR8269 | **Yes**: same firmware (4.1.0_0003) and identical Mi Home plugin |
| **Bluetooth, Standard Auth + MIoT spec** | [`yunmi.kettle.v13`](https://home.miot-spec.com/p/yunmi.kettle.v13), [`v14`](https://home.miot-spec.com/p/yunmi.kettle.v14), [`v15`](https://home.miot-spec.com/p/yunmi.kettle.v15), [`v16`](https://home.miot-spec.com/p/yunmi.kettle.v16) | Mi Smart Kettle Pro, 2022 and later (Telink 8251 chip) | **Beta** (0.9.0): not tested on a real kettle yet |
| **Bluetooth, legacy Mi login** | [`yunmi.kettle.v1`](https://home.miot-spec.com/p/yunmi.kettle.v1), [`v2`](https://home.miot-spec.com/p/yunmi.kettle.v2), [`v3`](https://home.miot-spec.com/p/yunmi.kettle.v3), [`v5`](https://home.miot-spec.com/p/yunmi.kettle.v5), `v6`, [`v7`](https://home.miot-spec.com/p/yunmi.kettle.v7) | Mi Smart Kettle (not Pro, YM-K1501), Viomi Smart Kettle — QN9022 (NXP) | **Beta** (0.9.0): not tested on a real kettle yet |
| | `yunmi.kettle.v4` | Mi Smart Kettle — QN9022 (NXP) | **Not yet**: product ID unknown, please open an issue if you have one |
| **Wi-Fi (miIO / MIoT spec)** | [`yunmi.kettle.v19`](https://home.miot-spec.com/p/yunmi.kettle.v19), [`xiaomi.kettle.v20`](https://home.miot-spec.com/p/xiaomi.kettle.v20), [`v21`](https://home.miot-spec.com/p/xiaomi.kettle.v21), [`ym3pro`](https://home.miot-spec.com/p/xiaomi.kettle.ym3pro) | Mi / Xiaomi Smart Kettle 2 Pro, Mijia Kettle 3 Pro | **Beta**: by IP address and token, no cloud |
| | `xiaomi.kettle.mek*`, `yunmi.kettle.r*`, other brands | hot water dispensers, tea bars | **No** |

**Beta models:** the protocols come from the Xiaomi Home app plugins and from projects that tested them on a real kettle ([kasiom/hass-yunmi-kettle-ble](https://github.com/kasiom/hass-yunmi-kettle-ble) and [opravdin/hass-yunmi-kettle-ble](https://github.com/opravdin/hass-yunmi-kettle-ble) on a v14, [perseus177/ha-xiaomi-kettle-ble](https://github.com/perseus177/ha-xiaomi-kettle-ble) on a v1). This integration was tested against simulated kettles only, and its drivers were checked against the official Xiaomi Home plugins (see below). If you have one of these kettles, please try it and [report](https://github.com/mirkokg/mi_kettle_pro/issues) what works and what doesn't, with the debug log.

Markets: v9 is sold in China, v10 in Hong Kong, v11 in Korea and v12 globally outside China (its firmware is on the Europe, Russia, US, Singapore, India and Taiwan servers). All four have the same firmware version 4.1.0 (v9 `4.1.0_0024`, the others `4.1.0_0003`). Markets, servers and the latest firmware of every model: [doc/models.md](doc/models.md#markets-servers-and-latest-firmware).

How to find the model ID:
- Setup with **Sign in with Xiaomi account** shows the model of every kettle on the account, and only offers the supported ones.
- Home Assistant's Bluetooth discovery recognises the model from the product ID the kettle advertises.
- Over Bluetooth, Pro gen 1 kettles advertise as `MiKetv9`, `MiKetv10`, `MiKetv11` or `MiKetv12`; all 2022 kettles (v13–v16) advertise as `MiKetv13`; the older Mi Smart Kettle and Viomi (v1–v7) all advertise as `MiKettle` (the model is told apart by the product ID). You can see the name in Home Assistant under **Settings > Devices & services > Bluetooth > Advertisement monitor**, or in any Bluetooth scanner app.
- The firmware version in the Xiaomi Home app: v9–v12 have `4.1.0_…`, v13–v16 `2.1.0_…`.

How this was checked: every kettle in Xiaomi's MIoT spec registry and the Xiaomi Home app was listed, and the Mi Home plugin and latest firmware of each Bluetooth model were downloaded from Xiaomi's servers and compared. v9 to v12 use byte-identical plugin code (it only picks a different privacy policy per model), and the firmware of all four contains the `AA01`–`AA05` service and Xiaomi Standard Auth. The v13 and v14 firmware has Standard Auth but no `AA0x` service.

The drivers of the beta models were then compared with their plugins field by field:
- **v1–v7:** both plugins (v1–v5 and v6/v7) use the same status bytes, units and settings writes as this integration. Neither has model-specific protocol code.
- **v13–v16:** the plugins of all four models are the same project (v15's is identical to v14's) and differ only in two UI widgets. They read and write the same 17 MIoT properties as this integration, with the same units (keep-warm time in half-hours) and value types.
- The login can't be checked this way: the Xiaomi Home app does it, not the plugin. It comes from the projects above that tested it on real kettles.

The full list of kettles, how to tell them apart, and the protocol of every model family (for adding support later) are in [doc/models.md](doc/models.md).

## Preparation
1. Recommended Version:
```
HA: 2025.5.3+
HACS: 2.0.5+
```
1. Check that your kettle is a supported model: `yunmi.kettle.v9` to `v12` (see [Supported Models](#supported-models)).
2. Make sure your Home Assistant has at least one available Bluetooth adapter which supports BLE 4.2+, or an ESPHome Bluetooth proxy near the kettle.
3. You **don't** need to look up the token yourself any more: setup can get it from your Xiaomi account or create one over Bluetooth (see [Configuration](#configuration)).
4. It is recommended to enable `Remember keep warm temperature after lifting kettle` in the Xiaomi Home app. The kettle will automatically enter keep-warm status when lifted and placed back.

## Installation

### 1. Install using [HACS](https://hacs.xyz/)
**Click**

[![Open your Home Assistant instance and open the Mi Smart Kettle Pro integration inside the Home Assistant Community Store.](https://my.home-assistant.io/badges/hacs_repository.svg)](https://my.home-assistant.io/redirect/hacs_repository/?owner=mirkokg&repository=mi_kettle_pro&category=integration)

Then, Open HACS > Search `Mi Smart Kettle Pro` and click **DOWNLOAD** 

### 2. Clone and Run Install Script

```bash
cd /tmp
git clone https://github.com/mirkokg/mi_kettle_pro.git
cd mi_kettle_pro
./install.sh <your HA directory>/config
```

### 3: Download [Releases](https://github.com/mirkokg/mi_kettle_pro/releases) and Copy Manually

copy `mi_kettle_pro/custom_components/mi_kettle_pro` folder to `<HA Directory>/config/custom_components` folder in your Home Assistant.

## Configuration

Put the kettle on its base. Home Assistant usually finds it by itself and shows it under **Settings > Devices & services > Discovered**. Otherwise choose **Add integration** and search for **Mi Smart Kettle Pro**.

Setup then asks how to get the kettle's token:

| Option | What happens |
|---|---|
| **Sign in with Xiaomi account** | Sign in with the account the kettle is paired with in Xiaomi Home (captcha and email/SMS code supported). Pick the kettle; token and MAC are filled in. The password isn't stored. |
| **Sign in with a QR code** | Scan the code with the Xiaomi Home app instead of typing the password. |
| **Set up without Xiaomi account** | Home Assistant binds the kettle over Bluetooth and creates a new token. **The Xiaomi Home app then can't control the kettle** until it's added there again. Mi Smart Kettle and Viomi kettles (v1–v7) keep the first token they get: this only works on a kettle that was never bound or was reset, and setting one up again needs the token from before (keep it: `config/.storage/core.config_entries`, field `device_token`). |
| **Enter token and MAC manually** | For a token you already have, for example from [Xiaomi-cloud-tokens-extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor). |
| **Wi-Fi kettle: enter token and IP address** | For the Smart Kettle 2 Pro and Kettle 3 Pro (beta). Give the kettle a fixed IP address in your router. The Xiaomi account sign-in also lists Wi-Fi kettles and fills in their IP address and token. |

Wi-Fi kettles are controlled on your network over Xiaomi's miIO protocol (UDP port 54321); Home Assistant doesn't use the Xiaomi cloud for them, and the Xiaomi Home app keeps working alongside.

All entity IDs are built from the **device name**. Details and screenshots: [wiki, Installation](https://github.com/mirkokg/mi_kettle_pro/wiki/Installation).

## Dashboard card
The integration includes a dashboard card styled after the Xiaomi Home app. It shows the screen the Xiaomi Home app uses for your kettle model:

- **Mi Smart Kettle Pro** (v9–v16): current temperature and status, the five keep-warm presets with temperature and duration.
- **Mi Smart Kettle** (v1–v5): coloured header with the temperature, keep-warm time, water temperature with preset buttons, keep-warm mode and "Extended warm up".
- **Viomi Smart Kettle** (v6/v7): white screen with the coloured temperature, drink modes (coffee, white tea, baby rice flour, milk powder), keep-warm time and water temperature pickers, and the shortcut settings.
- **Smart Kettle 2 Pro and Kettle 3 Pro** (Wi-Fi): the temperature header, what is running with Stop, Heat and Boil with their settings, and your extension modes, each with Start.

The colors follow the water temperature, and dark mode follows your Home Assistant theme.

![Mi Kettle Pro card](https://raw.githubusercontent.com/mirkokg/mi_kettle_pro/main/pictures/card.png)

<img src="https://raw.githubusercontent.com/mirkokg/mi_kettle_pro/main/pictures/card-wifi.png" alt="Card for the Wi-Fi kettles" width="380">

### Add the card
The card is installed and registered together with the integration, so there are no extra files to copy and no dashboard resource to add.

1. Install the integration, add your kettle and restart Home Assistant.
2. Open your dashboard and click the **pencil icon** (Edit dashboard) in the top right corner.
3. Click **Add card**, search for `Mi Kettle Pro Card` and select it. If it is not listed, choose **Manual** instead.
4. Enter this configuration and click **Save**:

```yaml
type: custom:mi-kettle-pro-card
```

The card finds the kettle's entities by itself, whatever the device is called, and picks the layout from the kettle model. With more than one kettle, choose which one with `entity` (any of its entities):

```yaml
type: custom:mi-kettle-pro-card
entity: sensor.kitchen_kettle_status
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `entity` | no | first kettle | Any entity of the kettle to show |
| `device_id` | no | | The kettle's device ID, instead of `entity` |
| `layout` | no | from the model | Force a layout: `pro`, `classic` (v1–v5) or `viomi` (v6/v7) |
| `name` | no | device name | Title shown on the card |
| `full_height` | no | `false` | Pro layouts (v9–v16): keep the full height of the phone screen above the settings. By default the card is a bit shorter there |
| `prefix` | no | | Older option: common part of the entity IDs, used to pick the kettle |

**Card problems**
- **`Custom element doesn't exist`, or an old version of the card:** restart Home Assistant, then hard-refresh the browser (Ctrl+Shift+R, or Cmd+Shift+R on Mac).
- **`Not connected` while the kettle works in Home Assistant:** check that `entity` (or `prefix`) points at this kettle.

## Entities
| Name | Type | Description |
|------|------|-------------|
| Status | sensor | `idle`, `heating`, `boiling`, `keeping_warm`, `cooling_down`, `sensor_fault` (attribute `raw_code`) |
| Current temperature | sensor | water temperature |
| Keep-warm elapsed | sensor | minutes spent keeping warm (valid while keeping warm) |
| Fault | sensor (diagnostic) | `none`, `heating`, `sensor`, `dry_boil` (attribute `raw_code`) |
| Active preset | select | active keep-warm preset, 1–5 |
| Preset N temperature | number | keep-warm temperature of preset N, 40–90 °C in 1 °C steps |
| Preset N keep-warm time | number | keep-warm duration of preset N: 1–24 h on v9–v12 (the Xiaomi Home app stops at 12 h, the firmware doesn't), 1–12 h on v13–v16 |
| Automatic heat preservation after boiling | switch | keep warm automatically after a boil (Mi Home option) |
| Remember keep warm temperature after lifting kettle | switch | resume keep-warm when the kettle is put back (Mi Home option) |
| Re-boil before keep warm | switch | v9–v12 only; write-only setting, the firmware does not report it back |
| Keep-warm temperature | number | v1–v7: keep-warm temperature, 40–90 °C |
| Keep-warm time | number | v1–v7: how long to keep warm, 1–12 h |
| Keep-warm mode | select | v1–v7: `boil_then_cool` (boil, then cool down to the temperature) or `heat_up` (warm up without boiling) |
| Do not boil again | switch | v1–v7 |
| Heating cycle | event | `heating_started`, `boil_finished`, `target_reached`, `stopped`; attributes `temperature`, `peak_temperature` (end events) |
| Connection | event | `connected`, `disconnected` |
| Fault event | event | `fault`, `fault_cleared`; attributes `error`, `raw_code`, `temperature` |
| Boil | button | patched firmware only (v12; created once the kettle reports it): boil when idle, stop when boiling, switch from keep warm to boiling ([doc](doc/patched-firmware-buttons.md)) |
| Keep warm | button | patched firmware only (v12): keep warm at the active preset when idle, off when keeping warm, switch from boiling to keep warm |
| Heat to temperature | water_heater | patched firmware 4.1.0_P004 only (v12): brings the water to 40–100 °C once, then off. Keep warm below 100 °C (less overshoot; 91–99 experimental), boil at 100. Shows in HomeKit as a thermostat ([doc](doc/patched-firmware-buttons.md#heat-to-temperature-homekit-and-siri)) |
| Connected | binary_sensor (diagnostic) | BLE link up and logged in. A disconnect can mean a lifted kettle, a power cut, range or another client |
| Active preset, Warm mode (raw), Memory, Cycle complete, Firmware version | sensor (diagnostic) | raw firmware fields |
| Signal strength | sensor (diagnostic, disabled by default) | advertisement RSSI |

Full event definitions, rules and more automation examples: [doc/events.md](doc/events.md).

### Example: silent notification when the water has boiled
```yaml
automation:
  - alias: Kettle boiled
    triggers:
      - trigger: state
        entity_id: event.mi_kettle_pro_heating_cycle
    conditions:
      - condition: template
        value_template: "{{ trigger.to_state.attributes.event_type == 'boil_finished' }}"
    actions:
      - action: notify.mobile_app_your_phone
        data:
          message: "Water boiled ({{ trigger.to_state.attributes.peak_temperature }} °C)"
```

## Instructions
1. Make sure there is always **enough water** in the kettle.
2. Heating is started with the kettle's buttons; the stock firmware has no BLE command for it (the patched firmware adds the Boil and Keep warm buttons). Home Assistant controls the settings (presets, keep-warm options) and reports what the kettle does.
3. Only one client can be connected at a time. While Home Assistant holds the connection, the Xiaomi Home app can't reach the kettle. To use the app, disable the device in Home Assistant first.
4. The integration does not change your presets on login. It only writes what you change through the entities.

## Troubleshooting
1. If the connection is intermittent, try lifting and replacing the kettle.
2. After updating the token, reload the integration for the change to take effect.
3. Settings changes are written with response. If they don't stick, check the logs for authentication (login) errors first.

## Acknowledgments

- **[XiaoMi/ha_xiaomi_home](https://github.com/XiaoMi/ha_xiaomi_home)**
- **[custom-components/ble_monitor](https://github.com/custom-components/ble_monitor)**
- **[anna-oake/xiaomi-kettle](https://github.com/anna-oake/xiaomi-kettle)**
- **[drndos/mikettle](https://github.com/drndos/mikettle)**
- **[perseus177/ha-xiaomi-kettle-ble](https://github.com/perseus177/ha-xiaomi-kettle-ble)**: Mi Smart Kettle (v1–v7) login, tested on a real v1
- **[opravdin/hass-yunmi-kettle-ble](https://github.com/opravdin/hass-yunmi-kettle-ble)** and **[kasiom/hass-yunmi-kettle-ble](https://github.com/kasiom/hass-yunmi-kettle-ble)**: Mi Smart Kettle Pro 2022 (v13–v16) protocol, captured from and tested on a real v14
- **[AlexxIT/go2rtc](https://github.com/AlexxIT/go2rtc)** and **[homebridge-xiaomi-camera](https://github.com/mirkokg/homebridge-xiaomi-camera)**: Xiaomi account login
- **[Tasmota MI32 bind key tool](https://github.com/tasmota/docs/blob/master/docs/extra_javascript/mi32/bindkey.js)**: Bluetooth binding sequence

This work was inspired by prior projects on Xiaomi device integration and protocol analysis.