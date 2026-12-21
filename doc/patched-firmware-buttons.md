# Boil and Keep warm buttons (patched firmware)

The stock firmware of the Mi Smart Kettle Pro has no Bluetooth command that starts or stops heating. A patched firmware adds one. It was made from the v12 firmware (`4.1.0_0003`) and tested on a real v12. On a kettle running it, the integration creates two buttons that work like the kettle's own buttons.

The patched firmware is not part of this repository. The buttons are created only after the kettle has reported a patched firmware version, so kettles on stock firmware never get them. The dashboard card shows them above the keep-warm settings whenever they exist.

If you flash a kettle back to stock firmware, the buttons stay but are **unavailable** and send nothing. Delete them on the device page if you don't want them.

| Firmware (Firmware version sensor) | Boil | Keep warm |
|---|---|---|
| `4.1.0_P004` | start and stop | yes |
| `4.1.0_P003` | start only | unavailable |
| anything else, stock `4.1.0_0003` included | not created | not created |

## What the buttons do

The kettle reports its state as the **Status** sensor. Each press acts on that state like the kettle's own buttons, except that each button also switches over from the other mode.

| Button | Status when pressed | Result |
|---|---|---|
| **Boil** | `idle` | boils |
| **Boil** | `heating` (a boil) | stops (kettle goes idle) |
| **Boil** | `boiling`, `cooling_down`, `keeping_warm` (the keep-warm cycle) | stops keep warm, then boils |
| **Keep warm** | `idle` | keeps warm at the **active preset** |
| **Keep warm** | `boiling`, `cooling_down`, `keeping_warm` (the keep-warm cycle) | keep warm off |
| **Keep warm** | `heating` (a boil) | stops the boil, then keeps warm |

Keep warm uses the preset that is active on the kettle (the **Active preset** select). It does not change the preset.

On a keep-warm start the kettle spends about 2 s choosing the temperature. During that time it still reports `idle`, and then `boiling` while it heats up, `cooling_down` and `keeping_warm`.

A press waits up to 2 s until the status shows the change. So pressing **Boil** twice boils and then stops, the same as on the kettle. A switch from one mode to the other stops the kettle first, waits until it reports idle, pauses briefly, then starts the other mode; it takes about 1–2 s.

### In the dashboard card
The Mi Smart Kettle Pro screen of the card shows **Boil** and **Keep warm** above the keep-warm settings. A button lights up while it is active: Boil while the kettle boils, Keep warm during the whole keep-warm cycle. After a press, the button pulses until the press has finished and the status has changed. Errors appear as a notification at the bottom of the screen.

### Differences from the kettle's buttons
- On the kettle, boil only stops keep warm, and keep warm does nothing during a boil. The buttons switch to the other mode instead. This includes the first 2 s after a Keep warm press: **Boil** then switches to boiling.
- On the kettle, pressing keep warm again within 2 s steps to the next preset. The **Keep warm** button does nothing in that window. Pick the preset with the **Active preset** select instead.
- When the kettle reports a fault, both buttons refuse with an error.
- The kettle beeps for each command. A switch between boil and keep warm therefore beeps twice: one stop and one start.

## Using them in automations

The buttons are ordinary `button` entities: call `button.press`. Because a press can also stop the kettle, check the **Status** sensor first if an automation must only start, never stop:

```yaml
action:
  - condition: state
    entity_id: sensor.mi_kettle_pro_status
    state: idle
  - action: button.press
    target:
      entity_id: button.mi_kettle_pro_boil
```

Your entity ids depend on the device name. Make sure there is enough water in the kettle.

## Heat to temperature (HomeKit and Siri)

With firmware 4.1.0_P004 the kettle also gets a **Heat to temperature** entity (`water_heater`). It brings the water to a temperature you choose, 40–100 °C, once, and then turns itself off:

- **Setting a temperature starts it** (so does switching it on: operation mode **Electric**, or `water_heater.turn_on`). It ends as soon as the water reaches the target and goes back to **Off** by itself. There is no way to set a target without heating.
- **Below 100 °C** it uses keep warm, with the active preset set to your target for the run. The kettle then eases off near the target itself instead of heating at full power, so it overshoots less than a stopped boil. Home Assistant stops it once the target is reached and puts your preset temperature back.
- **91–99 °C is experimental.** The Mi Home app stops presets at 90 °C; the firmware accepts higher values, but keep warm that close to boiling is not verified yet.
- **100 °C** is a normal boil that the kettle ends itself.
- **Safety limit:** a run that hasn't reached its target after 15 minutes is stopped and the preset put back (water near boiling may never settle at 95–99 °C, for example at altitude).
- **Water already hotter than the target:** nothing is switched on. It stays on until the water has cooled to the target, then Off, so it can tell you when the water is ready.
- Lifting the kettle, pressing its button or a fault ends it (Off) and puts the preset back. Switching it off stops the kettle.
- If Home Assistant restarts during a keep-warm run, the preset is put back (and the run stopped) the next time the kettle connects.

**HomeKit:** expose the entity with the HomeKit Bridge. The Home app shows it as a thermostat with Off / Heat, the target temperature (40–100 °C) and the water temperature. "Hey Siri, heat the kettle to 80 degrees" sets the target and starts heating in one go; "turn on the kettle" heats to the last target.

In automations:

```yaml
action:
  - action: water_heater.set_temperature
    target:
      entity_id: water_heater.mi_kettle_pro_heat_to_temperature
    data:
      temperature: 80
  - action: water_heater.turn_on
    target:
      entity_id: water_heater.mi_kettle_pro_heat_to_temperature
```

## How it works

The patched firmware watches the second byte of the `AA01` setting (`warmMode`). A write with a tag in the upper bits makes the firmware press a button internally. It then removes the tag, so the setting saved to the kettle stays your normal `warmMode` value.

| `AA01` write | Firmware does | Kettle state it acts in |
|---|---|---|
| `[preset, 0xA0 \| warmMode]` | press boil | idle |
| `[preset, 0xB0 \| warmMode]` | press boil (stop) | boiling or any keep-warm phase |
| `[preset, 0xC0 \| warmMode]` | press keep warm | idle |

In any other state the firmware ignores the command. The integration always sends the active preset and `warmMode` from the latest status, so neither setting changes. A tagged write on stock firmware would be stored as a wrong `warmMode` setting. That is why the integration only sends tags when the firmware version is one of the patched versions above.
