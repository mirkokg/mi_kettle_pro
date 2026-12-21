# Changelog

Notable changes to this integration. Full notes for each version are on the [releases page](https://github.com/mirkokg/mi_kettle_pro/releases).

## [0.12.1-beta.2] - 2026-12-21

Pre-release for testing.

### Changed
- **Heat to temperature**: setting a temperature now also starts heating, so "Hey Siri, heat the kettle to 50 degrees" works in one step (HomeKit only sets the target).

## [0.12.1-beta.1] - 2026-12-21

Pre-release for testing.

### Changed
- **Heat to temperature** (v12, patched firmware): below 100 °C it now heats with keep warm, with the active preset set to the target for the run and put back afterwards, so the kettle eases off near the target instead of overshooting after a full-power boil. 91–99 °C is experimental (above the app's preset range). 100 °C is a normal boil.
- **Heat to temperature**: a run that hasn't reached its target after 15 minutes is stopped.
- **Heat to temperature**: when the water is already hotter than the target, it now stays on until the water has cooled to the target, then turns off.

## [0.12.0] - 2026-12-21

### Added
- Mi Smart Kettle Pro (v12) with the patched firmware 4.1.0_P004: **Heat to temperature** (`water_heater`). Heats the water once to 40–100 °C and turns itself off; presets stay untouched. Through the HomeKit Bridge it shows as a thermostat, so the Home app and Siri can heat the kettle to a temperature.

## [0.11.2] - 2026-12-21

Dashboard card only.

### Changed
- Mi Smart Kettle Pro (v9–v16): less empty space above the settings. The card now uses a slightly shorter screen there; the water, bubbles and boiling surface keep their place at the top edge of the settings card. Set `full_height: true` for the full phone height of 0.11.1.

## [0.11.1] - 2026-12-21

Dashboard card only.

### Fixed
- The wave animation blinked in Safari every couple of seconds. The waves are now drawn so that WebKit has nothing to repaint when they loop.
- The fault card on the Mi Smart Kettle Pro layouts ran past the edge of the card.

### Changed
- Mi Smart Kettle Pro (v9–v12) and Pro 2 (v13–v16): the card now has the proportions of a phone screen and places everything where the plugin of its model does. The water sits low, at the top edge of the settings card, with the bubbles rising from behind it (checked against a published screenshot of the app). On v9–v12 the water lowers and changes colour step by step between cold and warm, and gives way to the boiling surface when hot; v13–v16 use their own plugin's layout and waves. The boiling surface was redrawn from the app's animation frame by frame.
- Pro layouts: the background changes colour the way the app does when the temperature level changes.
- Wi-Fi kettles: above 80 °C the wave is replaced by the boiling surface, as in the app.
- Mi Kettle (v1–v5): the device name is white, and the light glow is drawn over the bubbles, as in the app.

## [0.11.0] - 2026-12-21

Support for the **Wi-Fi kettles** (beta): Mi Smart Kettle 2 Pro (`yunmi.kettle.v19`), Xiaomi Smart Kettle 2 Pro (`xiaomi.kettle.v20`, `v21`) and Mijia Kettle 3 Pro (`xiaomi.kettle.ym3pro`). Home Assistant talks to them on your network over miIO (UDP 54321) with the device token; no cloud. Tested against a simulated kettle, not yet on a real one: please [report](https://github.com/mirkokg/mi_kettle_pro/issues) what works. Bluetooth kettles are unchanged.

### Added
- Setup: **Wi-Fi kettle: enter token and IP address**. Sign in with Xiaomi account also lists Wi-Fi kettles and fills in the IP address and token. The options let you change the IP address and token.
- Entities for the Wi-Fi kettles: status, water and target temperature, fault, running program, lifted, warming time; Heat and Boil settings (temperature, keep warm, keep-warm temperature and time); switches for lift memory, boil and keep-warm reminders, do not disturb, knob temperature modes (Kettle 2 Pro) and power; **Boil**, **Heat** and **Stop** buttons; a **Mode** select that starts Boil, Heat or a custom mode; heating-cycle and fault events; firmware version and Wi-Fi signal.
- Actions to save and delete custom modes, knob presets and drink reminders, including settings the Xiaomi Home plugin reads but doesn't show.
- Dashboard card: a layout for the Wi-Fi kettles after their Xiaomi Home screens, with Start on every mode, Stop (asking first, like the app, when it would also cancel keep warm), and the Heat and Boil settings. The Kettle 3 Pro gets its own variant: one Heat card whose temperature goes on to Boil, and the state under the kettle name.
- [doc/features.md](doc/features.md): sensors, settings, actions and events per model.

### Changed
- Dashboard card: every layout now follows the Xiaomi Home plugin of its model more closely. Mi Smart Kettle Pro (v9–v12) and Pro 2 (v13–v16): the plugin's error card and "Connecting device…" screen, bubbles and waves per temperature level, "Kept warm for 1 h and 25 min", controls greyed out while offline or faulted, and the plugin's sizes and dark colours; v13–v16 keep their own rules (waves shown, black dark mode, larger number). Mi Kettle (v1–v5) and Viomi (v6/v7): layouts, texts, bubbles, background circles and the temperature ruler after their plugins.
- Kettle 3 Pro: the Heat temperature goes up to Boil (99 °C), like its app; 91–98 °C are refused.
- Mi Smart Kettle Pro 2 (v13–v16): a preset can keep warm for as little as 0.5 h, the range of its app (was 1 h).
- [doc/models.md](doc/models.md): the Mi Kettle and Viomi kettles (v1–v7) have no remote start or stop over Bluetooth. A second check of their firmware confirmed it.

### Fixed
- Changing the options (token, MAC, poll interval) now reloads the integration; before, it took a Home Assistant restart.

## [0.10.1] - 2026-12-20

### Changed
- Mi Smart Kettle Pro (v9–v12): a preset can keep warm for up to **24 h** (was 12 h). The Xiaomi Home app stops at 12 h, but the firmware accepts longer times: its preset write stores the duration as it is and counts the keep-warm time without a 12 h limit (checked in the v9, v10, v11 and v12 firmware). The card's Duration slider follows. v13–v16 stay at 12 h.

## [0.10.0] - 2026-12-19

**Boil** and **Keep warm** buttons for a Mi Smart Kettle Pro running the patched firmware, and fixes from checking every supported model against its Xiaomi Home plugin. Kettles on stock firmware get the fixes and no new entities. Same content as the pre-releases 0.10.0-beta.1 to beta.3, plus the fixes.

### Added
- **Boil** and **Keep warm** buttons for a Mi Smart Kettle Pro (v12) running the patched firmware (`4.1.0_P004`; `4.1.0_P003` can only start boiling). They are created only once the kettle reports that firmware, so kettles on stock firmware never get them. They act like the kettle's own buttons, and each one also switches over from the other mode: Boil during keep warm switches to boiling, Keep warm during a boil switches to keep warm. See [doc/patched-firmware-buttons.md](https://github.com/mirkokg/mi_kettle_pro/blob/main/doc/patched-firmware-buttons.md).
- Dashboard card: Boil and Keep warm on the Mi Smart Kettle Pro screen when the buttons exist. They light up while boiling or keeping warm, and pulse until a press has finished.

### Fixed
- Status and Fault sensors stopped updating when a kettle sent a code the integration doesn't know (e.g. the Viomi kettle's error bitmask or status 4). Such a code now shows as unknown; `raw_code` keeps the value.
- Mi Smart Kettle Pro 2022 (v13–v16): settings are written as 1-byte values, as the Xiaomi Home app sends them. The keep-warm time of a preset was written as a 2-byte value when the kettle reported it that way.
- Mi Kettle / Viomi Kettle (v1–v7): a kettle that doesn't report its firmware version no longer fails to connect.

### Changed
- README and doc/models.md: how the drivers were checked against the Xiaomi Home plugins (v9–v11 use v12's plugin byte for byte); the v13–v16 plugins are readable, not encrypted; preset temperature in 1 °C steps.
- zh-Hans translation: removed the names of the retired Heat/Warm buttons.

## [0.9.1] - 2026-12-18

### Added
- **`yunmi.kettle.v6`** (Viomi Smart Kettle, beta). Its MiBeacon product ID (887) was recovered by decrypting the model's OTA firmware, so the legacy login works for it like v7.
- [doc/ota-decryption.md](https://github.com/mirkokg/mi_kettle_pro/blob/main/doc/ota-decryption.md): how the QN902x (NXP/Quintic) kettle OTA images are encrypted and read, including the SDK default AES key the firmware ships with.

### Changed
- All legacy kettles (v1–v7, Viomi included) are now known to advertise as `MiKettle`; added a Bluetooth discovery matcher for it. Discovery still identifies the exact model from the FE95 product ID.
- Discovery no longer guesses a specific legacy model from the shared `MiKettle` name — the product ID decides, so a wrong guess can't break the login.
- doc/models.md: corrected the gen-0 chip to QN902x (not Telink); documented the advertised name, product IDs (incl. v6) and why v4/v8 are absent.

## [0.9.0] - 2026-12-18

Support for every Xiaomi Bluetooth kettle. The Mi Smart Kettle Pro v9–v12 works as before (an existing setup upgrades without changes; checked entity by entity). The new models are marked **beta**: they were tested against simulated kettles only, not yet on real ones. If you have one, please [report](https://github.com/mirkokg/mi_kettle_pro/issues) what works, with the debug log.

Same content as the pre-release 0.9.0-beta.1, plus a note in the docs that v1–v7 kettles keep the first token they get.

### Added
- **Mi Smart Kettle Pro 2022** (`yunmi.kettle.v13`, `v14`, `v15`, `v16`): MIoT spec properties over Bluetooth after the same Standard Auth login. Same entities as v9–v12 except the reboil switch. Based on [opravdin/hass-yunmi-kettle-ble](https://github.com/opravdin/hass-yunmi-kettle-ble) and [kasiom/hass-yunmi-kettle-ble](https://github.com/kasiom/hass-yunmi-kettle-ble) (tested on a real v14) and the v13–v16 Xiaomi Home plugin.
- **Mi Smart Kettle and Viomi Smart Kettle** (`yunmi.kettle.v1`, `v2`, `v3`, `v5`, `v7`): legacy Mi login. Entities: keep-warm temperature, keep-warm time, keep-warm mode, "Do not boil again", "Extended warm up", status, temperature, fault, time kept warm. Based on [perseus177/ha-xiaomi-kettle-ble](https://github.com/perseus177/ha-xiaomi-kettle-ble) (tested on a real v1) and the v1–v7 Xiaomi Home plugins. `v4` and `v6` follow once their product ID is known.
- **Card layout per model**, like the Xiaomi Home app: the Mi Smart Kettle Pro screen (v13–v16 without the waves, as in their app), the Mi Smart Kettle screen (v1–v5) and the Viomi Smart Kettle screen (v6/v7).
- Bluetooth discovery recognises every supported model from the product ID in its advertisement.
- Manual setup asks for the model. "Set up without Xiaomi account" also works for v1–v7 that were never bound or were reset: they keep the first token they get, so setting one up again needs the token from before.

### Changed
- The card finds the kettle's entities itself, whatever the device is called; `prefix` is no longer needed. New options `entity`, `device_id` and `layout`.
- The device page shows the model ID.

### Fixed
- The card showed "Not connected" when the entity IDs didn't start with the default prefix.

## [0.8.1] - 2026-12-18

### Fixed
- Setup only offers kettles that work with this integration: `yunmi.kettle.v9`, `v10`, `v11` and `v12`. Before, discovery and the Xiaomi account list also offered the 2022 Mi Smart Kettle Pro (`v13` to `v16`), the Mi Smart Kettle 2 Pro and Viomi water dispensers, which can't be controlled. If the account only has other models, setup now says which.

### Changed
- README: exact list of supported models, how they were checked, and how to find your model ID. `v13` to `v16` were listed as "likely supported" but use a different protocol.
- New [doc/models.md](https://github.com/mirkokg/mi_kettle_pro/blob/main/doc/models.md): every kettle in the Xiaomi Home app grouped by protocol, how to tell them apart, and the protocol of each family, for adding support for more models later.

## [0.8.0] - 2026-12-18

Signing in with a Xiaomi account and binding over Bluetooth were tested with a test account and a simulated kettle, not yet with a real Xiaomi account and kettle. If something doesn't work, please [open an issue](https://github.com/mirkokg/mi_kettle_pro/issues) with the debug log.

### Added
- **Get the token from your Xiaomi account.** Setup can sign in with the Xiaomi account (password with captcha and email/SMS code, or a QR code scanned with the Xiaomi Home app), lists the kettles on the account and fills in token and MAC. The password and session aren't stored.
- **Set up without Xiaomi account.** Home Assistant can bind the kettle over Bluetooth itself (Xiaomi "Standard Auth" registration) and create a new token. The Xiaomi Home app then can't control the kettle until it's added there again.
- **Bluetooth discovery.** Home Assistant finds kettles that advertise as `MiKet…` and offers to set them up.
- Setup starts with a menu to choose how to get the token.

### Changed
- The MAC address is accepted in any format (`a4c138123456`, `a4-c1-…`) and saved as `A4:C1:38:12:34:56`. Before, anything but uppercase with colons was accepted but never matched the kettle.
- The manual form keeps what you typed after an error and shows the error under the field.
- Setup guide with screenshots: [wiki, Setup options](https://github.com/mirkokg/mi_kettle_pro/wiki/Setup).
- Removed the unused heating temperature, keep-warm temperature and poll interval fields from setup.
- README: new setup section; fixed the folder name in the manual install steps.

## [0.7.0] - 2026-12-16

### Added
- **Heating cycle event** for automations: `heating_started`, `boil_finished`, `target_reached` and `stopped`. Use it to get a phone notification when the water has boiled.
- **Connection event**: `connected` and `disconnected`.
- **Fault event**: `fault` and `fault_cleared`, with the error (`heating`, `sensor` or `dry_boil`).
- **Connected** diagnostic binary sensor: on while the Bluetooth link is up and the login succeeded.
- Event reference with automation examples in [doc/events.md](https://github.com/mirkokg/mi_kettle_pro/blob/main/doc/events.md).

### Fixed
- **Duplicate notifications after the kettle reconnects**, which caused failed logins, repeated connection attempts and unwanted beeps. The old Bluetooth client is now always closed after an unexpected disconnect. Thanks to @TierForger for finding the cause and fixing it ([#5](https://github.com/mirkokg/mi_kettle_pro/pull/5)).

### Changed
- Errors while closing the Bluetooth client are now logged instead of ignored.
- README: updated entity list and instructions, dashboard card screenshot and setup steps.

## [0.6.4] - 2026-12-16

### Added
- Integration icon, shown in Home Assistant 2026.3 and newer.

## [0.6.3] - 2026-12-14

### Fixed
- Login failed after the kettle reconnected (`Expected response 00000100 not received at step 'app random: frame'`) until Home Assistant was restarted. Duplicate login messages are now dropped.

## [0.6.2] - 2026-12-13

### Added
- Debug logging of every login message, and login errors that name the step that failed.

### Fixed
- The "already logged in" reply is now recognised inside a longer notification.

## [0.6.1] - 2026-12-10

### Changed
- Connection retries use the best available Bluetooth proxy.
- Reconnects as soon as the kettle advertises again, instead of checking every 10 seconds.

## [0.6.0] - 2026-12-10

### Changed
- Dashboard card redesigned to match the Xiaomi Home app.

## [0.5.3] - 2026-12-09

### Fixed
- Card: the slider knob now stays at the edge of the filled part while dragging.

### Changed
- Card: more padding in the settings panel.

## [0.5.2] - 2026-12-09

### Changed
- Card: more padding in the settings panel and a subtler wave.

## [0.5.1] - 2026-12-09

### Changed
- Card: background, wave and bubble colors fade between temperature levels.

## [0.5.0] - 2026-12-09

### Added
- Dashboard card styled after the Xiaomi Home app, installed together with the integration.

### Fixed
- The integration failed to load with `ModuleNotFoundError`.
- Settings changes were silently dropped by the kettle.
- Preset temperature range is now 40–90 °C.

[0.7.0]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.6.4...v0.7.0
[0.6.4]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.6.3...v0.6.4
[0.6.3]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.6.2...v0.6.3
[0.6.2]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.6.1...v0.6.2
[0.6.1]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.6.0...v0.6.1
[0.6.0]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.5.3...v0.6.0
[0.5.3]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.5.2...v0.5.3
[0.5.2]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.5.1...v0.5.2
[0.5.1]: https://github.com/mirkokg/mi_kettle_pro/compare/v0.5.0...v0.5.1
[0.5.0]: https://github.com/mirkokg/mi_kettle_pro/releases/tag/v0.5.0
