# Mi Kettle Pro - Home Assistant integration for remote control of the Xiaomi Mi Smart Kettle Pro
![Product](https://raw.githubusercontent.com/mirkokg/mi_kettle_pro/main/pictures/mi_kettle_pro.png)

This project adds support for the Xiaomi Kettle Pro to Home Assistant. It establishes a direct local connection to your kettle, which allows you to control it from anywhere using Home Assistant. Currently, it is confirmed to work with the `yunmi.kettle.v9` and should support `v10` to `v16`. If your Kettle Pro is still your faithful companion today, please give it a try!

## Functionality
- Set the temperature of mode: heating, warming
- Heat the water to the set temperature 
- Keep water warm according to the set temperature 
- monitor water temperature, device status

## Supported Models
- yunmi.kettle.v9
- yunmi.kettle.v10 to v16 (likely supported)

`yunmi.kettle.v9` serves as the testing device (`mjhwsh02ym` on a label on the bottom of the device). Other models are likely supported since they all share the **Mi Smart Kettle Pro** name. You can verify device name [here](https://home.miot-spec.com/s/yunmi.kettle.v10).

## Preparation
1. Recommended Version:
```
HA: 2025.5.3+
HACS: 2.0.5+
```
1. Make sure your **Xiaomi Home app** can control your device.
2. Get your device **token**, **model**, and **MAC address** by following this project: [Xiaomi-cloud-tokens-extractor](https://github.com/PiotrMachowski/Xiaomi-cloud-tokens-extractor).
3. Check that your kettle model is in the range yunmi.kettle.`v9` to `v16`.
4. Make sure your Home Assistant has at least one available Bluetooth adapter which supports BLE 4.2+.
5. It is recommended to enable `Remember keep warm temperature after lifting kettle` in the Xiaomi Home app. The kettle will automatically enter keep-warm status when lifted and placed back.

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

copy `mi_kettle_pro/custom_components/xiaomi_home` folder to `<HA Directory>/config/custom_components` folder in your Home Assistant.

## Configuration

Add a new entry for one device in the Home Assistant UI:
- **Set Heating Temperature**: The target temperature when the `Heat` button is pressed.
- **Set Warming Temperature**: The target temperature when the `Warm` button is pressed.

## Dashboard card
The integration includes a dashboard card styled after the Xiaomi Home app. It shows the current temperature and status, and lets you pick one of the five keep-warm presets and change its temperature and duration. The background color follows the water temperature, and dark mode follows your Home Assistant theme.

![Mi Kettle Pro card](https://raw.githubusercontent.com/mirkokg/mi_kettle_pro/main/pictures/card.png)

### Add the card
The card is installed and registered together with the integration, so there are no extra files to copy and no dashboard resource to add.

1. Install the integration, add your kettle and restart Home Assistant.
2. Open your dashboard and click the **pencil icon** (Edit dashboard) in the top right corner.
3. Click **Add card**, search for `Mi Kettle Pro Card` and select it. If it is not listed, choose **Manual** instead.
4. Enter this configuration and click **Save**:

```yaml
type: custom:mi-kettle-pro-card
prefix: mi_smart_kettle_pro
```

`prefix` must match your entity IDs. To find it, open **Developer Tools > States** and look for the entity ending in `_current_temperature`. The prefix is the part between `sensor.` and `_current_temperature`. For example, for `sensor.kitchen_mi_kettle_pro_current_temperature` use:

```yaml
type: custom:mi-kettle-pro-card
prefix: kitchen_mi_kettle_pro
```

| Option | Required | Default | Description |
|--------|----------|---------|-------------|
| `prefix` | no | `mi_smart_kettle_pro` | Common part of your kettle's entity IDs |
| `name` | no | `Mi Smart Kettle Pro` | Title shown on the card |

**Card problems**
- **`Custom element doesn't exist`, or an old version of the card:** restart Home Assistant, then hard-refresh the browser (Ctrl+Shift+R, or Cmd+Shift+R on Mac).
- **`Not connected` while the kettle works in Home Assistant:** check that `prefix` matches your entity IDs.

## Entities
| Name | Type | Usage | Description |
|----------------------|------|-------|-------------|
| Heat | button | set heating mode | When the button is pressed, the kettle is set to heating mode first. After the water temperature reaches the target temperature, the kettle switches to warming mode |
| Set Heating Temperature | number | set heating temperature | min: 50, max: 100 |
| Warm | button | set warming mode | |
| Set keep-warm Temperature | number | set keep-warm temperature | min: 10, max: 90 |
| Operational Mode | sensor | whether the device is controllable | value: `control`, `monitor` |
| Current Temperature | sensor | current water temperature | |
| Status | sensor | kettle status | value: `cooling`, `heating`, `keeping` `warm`, `idle` |
| Heating cycle | event | fires when heating starts and when a heating cycle ends | event types: `heating_started`, `boil_finished`, `target_reached` (heated to a lower keep-warm target), `stopped` (ended below boiling without reaching keep-warm); attributes `temperature`, `peak_temperature` (end events) |
| Connection | event | BLE link changes | event types: `connected`, `disconnected` |
| Fault event | event | fault code changes (AA02 byte 3) | event types: `fault`, `fault_cleared`; attributes `error` (`heating`/`sensor`/`dry_boil`), `raw_code`, `temperature` |
| Connected | binary_sensor | BLE link up and logged in (diagnostic) | a disconnect can mean lifted kettle, power cut, range or another client; it does not tell them apart |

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
2. Remote control is only possible by pressing the kettle's boil physical button (requires enabling `Automatic heat preservation after boiling` in the Xiaomi Home app), or by pressing the second physical keep-warm button to set in the warming mode. If the device status is idle, the component cannot control the kettle.
3. Only one application can control your device at a time - either this component or the Xiaomi Home app. If you want to control your device using the Xiaomi Home app, please disable the device in Home Assistant first.
4. When the login process finishes, the component will update mode config `3` and `4` on your device as follows:

| Mode | Edit | Description |
|------|------|-------------|
| `0` | no | - |
| `1` | no | - |
| `2` | no | - |
| `3` | **yes** | warming mode, Temperature: `warming temperature`, Duration: 12 hours |
| `4` | **yes** | heating mode, Temperature: `heating temperature`, Duration: 1 hours |

## Troubleshooting
1. If the connection is intermittent, try lifting and replacing the kettle.
2. If the mode buttons are disabled, please short-press the second physical keep-warm button to activate the warming mode, indicated by the warming LED turning on.
3. After updating the token, reload the component for the changes to take effect.

## Acknowledgments

- **[XiaoMi/ha_xiaomi_home](https://github.com/XiaoMi/ha_xiaomi_home)**
- **[custom-components/ble_monitor](https://github.com/custom-components/ble_monitor)**
- **[anna-oake/xiaomi-kettle](https://github.com/anna-oake/xiaomi-kettle)**
- **[drndos/mikettle](https://github.com/drndos/mikettle)**

This work was inspired by prior projects on Xiaomi device integration and protocol analysis.