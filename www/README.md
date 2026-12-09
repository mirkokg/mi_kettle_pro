# Mi Kettle Pro Card

A Lovelace card styled after the Mi Home "Mi Smart Kettle Pro" screen — big current-temperature
hero with a temperature-driven background (blue → orange → red), animated water surface + bubbles,
the five keep-warm preset gears, and the Temperature / Duration sliders.

All colours, temperature thresholds, wave geometry and animation timings were extracted from the
Mi Home React Native plugin (`yunmi.kettle.v12`) so the look matches the app, including dark mode.

![preview](preview.png)

## Install

**Nothing to copy.** The card ships inside the integration
(`custom_components/mi_kettle_pro/frontend/mi-kettle-pro-card.js`); the integration serves it at
`/mi_kettle_pro/mi-kettle-pro-card.js` and auto-registers it with the frontend on setup. After the
integration is installed and Home Assistant restarted, just add the card to a dashboard:

```yaml
type: custom:mi-kettle-pro-card
prefix: mi_smart_kettle_pro   # entity-id slug of your device (default)
# name: Mi Smart Kettle Pro   # optional header title
```

> If a browser cache hides a card update after an integration upgrade, hard-refresh
> (Ctrl/Cmd-Shift-R). The auto-registration appends `?v=<version>` to bust the cache on version bumps.

The `prefix` is the slug Home Assistant used for your device's entity ids (check
**Developer Tools → States**, e.g. `sensor.mi_smart_kettle_pro_current_temperature`). If your
entity ids differ, override individually: `current_temperature`, `status`, `fault`,
`active_preset`.

## Behaviour (from the plugin)

| temperature | background | surface / bubbles |
|---|---|---|
| ≤ 40 °C | blue `#4061DA` | gentle, `#AEE7FF`, slow |
| 40–80 °C | orange `#FF7D00` | vigorous, `#FFF6B0`, fast |
| > 80 °C | red `#D2290C` | strong, `#FFF6B0` |
| disconnected | navy `#21334A` | off |
| fault | blue `#4061DA` | — |

- Tapping a preset gear selects it; the Temperature / Duration sliders then control that preset.
- Dark mode follows your Home Assistant theme (sheet turns black, matching Mi Home).
