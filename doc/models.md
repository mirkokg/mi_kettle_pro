# Kettle models and their protocols

Which Xiaomi / Viomi kettles exist in the Xiaomi Home app, which ones this integration supports, and how each family talks. Written so that support for more models can be added later.

Short answer: **`yunmi.kettle.v9`, `v10`, `v11` and `v12` work.** v1–v7, v13–v16 and the Wi-Fi kettles v19, v20, v21 and ym3pro are supported as beta. Everything else uses a different protocol. The models are grouped below by the protocol they use.

Which entities, settings, actions and events each model gets: [features.md](features.md).

## How this was checked (December 2026)

- **Which kettles exist:** every model with a kettle spec in Xiaomi's public MIoT spec registry (`miot-spec.org`, 94 models, most of them unreleased test entries), every product found by searching the [miot-spec.com](https://home.miot-spec.com) product directory, and every `yunmi.kettle.v*`, `yunmi.kettle.r*`, `xiaomi.kettle.v*` and `viomi.kettle.v*` name up to 30. A model counts as "in the Xiaomi Home app" if Xiaomi's plugin service returns a device plugin for it.
- **Protocol:** the Xiaomi Home device plugin of every model (downloaded from Xiaomi's servers), the latest firmware of every Bluetooth model, and the published MIoT specs. All plugins are readable JavaScript. In the v13–v16 bundles the module sources sit between NUL bytes, so they need splitting first; they are not encrypted.
- **Product names, chips and release dates:** the miot-spec.com product directory.
- **Spec over Bluetooth (v13–v16):** the Xiaomi Home Android app, which implements the transport.
- **Drivers against the plugins (19 December 2026):** each driver was compared field by field with its models' plugins: characteristics, status bytes, units, value types, settings writes, and what the plugin does on connect. The results are in each family's section below. The plugins don't contain the login (the Xiaomi Home app does it), so the evidence for the login is the firmware and the community projects that tested it on real kettles.

No decompiled Xiaomi code is included here: this page describes the protocols.

Each model ID in the tables below links to that model's MIoT spec on [miot-spec.com](https://home.miot-spec.com) (`https://home.miot-spec.com/p/<model>`). `v4` and `v6` are not linked: neither has a product page or a MIoT spec entry there.

## All kettles in the Xiaomi Home app, by protocol

### 1. Bluetooth, Standard Auth + `AA0x` service: [Pro gen 1](#pro-gen-1-v9v12): **supported**

| Model ID | Product | Works |
|---|---|---|
| [`yunmi.kettle.v12`](https://home.miot-spec.com/p/yunmi.kettle.v12) | Mi Smart Kettle Pro, global (MJHWSH02YM), 2020 — Telink TLSR8269 | **Yes**, tested |
| [`yunmi.kettle.v9`](https://home.miot-spec.com/p/yunmi.kettle.v9) | Mi Smart Kettle Pro, China (米家恒温电水壶 Pro, 2nd gen), 2020 — Telink TLSR8269 | **Yes** (same plugin code and firmware family) |
| [`yunmi.kettle.v10`](https://home.miot-spec.com/p/yunmi.kettle.v10) | Mi Smart Kettle Pro, Hong Kong, 2020 — Telink TLSR8269 | **Yes** (same firmware and plugin code) |
| [`yunmi.kettle.v11`](https://home.miot-spec.com/p/yunmi.kettle.v11) | Mi Smart Kettle Pro, Korea, 2020 — Telink TLSR8269 | **Yes** (same firmware and plugin code) |

### 2. Bluetooth, Standard Auth + MIoT spec over Bluetooth: [Pro gen 2](#pro-gen-2-v13v16): **beta** (since 0.9.0)

Same login as category 1. Supported since 0.9.0, not yet tested on a real kettle by this project; the protocol was tested on a real v14 by [opravdin/hass-yunmi-kettle-ble](https://github.com/opravdin/hass-yunmi-kettle-ble) and [kasiom/hass-yunmi-kettle-ble](https://github.com/kasiom/hass-yunmi-kettle-ble).

| Model ID | Product |
|---|---|
| [`yunmi.kettle.v13`](https://home.miot-spec.com/p/yunmi.kettle.v13) | 米家恒温电水壶 Pro, China, Telink 8251, 2022 |
| [`yunmi.kettle.v14`](https://home.miot-spec.com/p/yunmi.kettle.v14) | Mi Smart Kettle Pro, global, Telink 8251, 2022 |
| [`yunmi.kettle.v15`](https://home.miot-spec.com/p/yunmi.kettle.v15) | Mi Smart Kettle Pro, Korea, Telink 8251, 2023 |
| [`yunmi.kettle.v16`](https://home.miot-spec.com/p/yunmi.kettle.v16) | Mi Smart Kettle Pro, Hong Kong, Telink 8251, 2022 |

### 3. Bluetooth, legacy Mi login + `AA0x` service: [Kettle gen 0](#kettle-gen-0-v1v7): **beta** for v1, v2, v3, v5, v6, v7 (since 0.9.0)

Not yet tested on a real kettle by this project; the login was tested on a real v1 by [perseus177/ha-xiaomi-kettle-ble](https://github.com/perseus177/ha-xiaomi-kettle-ble). Only **v4** can't be added: the login needs the product ID, no v4 firmware image exists, and the ID isn't in the miot-spec registry. If you have a v4, please open an issue with its Bluetooth advertisement.

| Model ID | Product |
|---|---|
| [`yunmi.kettle.v1`](https://home.miot-spec.com/p/yunmi.kettle.v1) | 米家恒温电水壶 (Mi Smart Kettle), China, 2017 — QN9022 (NXP) |
| [`yunmi.kettle.v2`](https://home.miot-spec.com/p/yunmi.kettle.v2) | Mi Smart Kettle, global (YM-K1501) — QN9022 (NXP) |
| [`yunmi.kettle.v3`](https://home.miot-spec.com/p/yunmi.kettle.v3) | Mi Smart Kettle, Taiwan — QN9022 (NXP) |
| `yunmi.kettle.v4` | Mi Smart Kettle (no product page) — QN9022 (NXP) |
| [`yunmi.kettle.v5`](https://home.miot-spec.com/p/yunmi.kettle.v5) | Mi Smart Kettle, Korea — QN9022 (NXP) |
| `yunmi.kettle.v6` | Viomi Smart Kettle (no product page) — QN9022 (NXP) |
| [`yunmi.kettle.v7`](https://home.miot-spec.com/p/yunmi.kettle.v7) | Viomi Smart Kettle, global — QN9022 (NXP) |

`v4` is a real but obscure variant (it shares the v1–v5 Mi Home plugin), but Xiaomi publishes no v4 device image — `/home/latest_version` returns no firmware for it in any region — and the shared plugin carries no product ID, so v4's ID can't be recovered from any available source and needs a report from a real device. `v8` is not a product — Xiaomi's registry lists it as an empty entry (no plugin, no firmware), a reserved/abandoned number between the last QN902x kettle (v7) and the first Telink Pro (v9). How the v1–v7 firmware was read, and the default AES key, are in [ota-decryption.md](ota-decryption.md).

### 4. Wi-Fi, miIO / MIoT spec: [Wi-Fi kettles](#wi-fi-kettles-kettle-2-pro-and-3-pro): **beta**; [other devices](#other-kettle-type-devices): not supported

| Model ID | Product |
|---|---|
| [`yunmi.kettle.v19`](https://home.miot-spec.com/p/yunmi.kettle.v19) | 米家恒温电水壶 2 Pro (Mi Smart Kettle 2 Pro), China, 2022 — ESP32 |
| `xiaomi.kettle.v20` | Xiaomi Smart Kettle 2 Pro, EU, 2024 — ESP32 |
| `xiaomi.kettle.v21` | Xiaomi Smart Kettle 2 Pro, Taiwan, 2024 — ESP32 |
| `xiaomi.kettle.ym3pro` | 米家恒温电水壶 3 Pro (Mijia kettle 3 Pro), China, 2025 — Xiaomi `lx4` Wi-Fi module |
| `xiaomi.kettle.mek01`, `mek02`, `mek101`, `mek21` | Mijia / Xiaomi Smart Electric Hot Water Dispenser 5L (thermo pot), 2023–2026 |
| `yunmi.kettle.r1`, `r2`, `r3`, `r5`, `r7` | Viomi instant hot water dispensers |
| `morfun.kettle.mf809` | Morfun instant tea bar |
| `wxjzkj.kettle.lxj001`, `lxj002` | 李享佳 electric tea stoves |
| `xptech.kettle.xp001` | 享泡 smart electric kettle |

Registered in the spec registry but **not** available in the Xiaomi Home app (no device plugin, no product page): `ghome.kettle.sf009`, `golden.kettle.wd01ei`, `lxk.kettle.ysj`. About 60 more registry entries are unreleased `debug` specs (`miot.kettle.*`, `xptech.kettle.test*`, `yunmi.kettle.v17`, `v18`, `sh1`, …). No plugin exists for `yunmi.kettle.v8`.

### Telling the models apart

Pro gen 1 and Pro gen 2 look the same and are both sold as "Mi Smart Kettle Pro". Ways to tell:

| | Pro gen 1 (v9–v12) | Pro gen 2 (v13–v16) |
|---|---|---|
| Bluetooth name | `MiKetv9`, `MiKetv10`, `MiKetv11`, `MiKetv12` | `MiKetv13` (also on v14) |
| Firmware version in Xiaomi Home | `4.1.0_…` | `2.1.0_…` |
| Product ID in the `FE95` advertisement | 1497 / 2526 / 2527 / 2528 | 6153 / 6735 / 6736 / 6737 |
| Chip | Telink TLSR8269 | Telink TLSR8251 |

Product IDs of all models: v1 131, v2 275, v3 395, v5 738, v6 887, v7 1116, v9 1497, v10 2526, v11 2527, v12 2528, v13 6153, v14 6735, v15 6736, v16 6737, v19 9309, `xiaomi.kettle.v20` 19265, `v21` 19266, `ym3pro` 23013. Xiaomi Bluetooth devices broadcast it in the `FE95` service data (MiBeacon), so discovery matches on it rather than the name. The v1–v3, v5–v7 IDs were read from the MiBeacon template (`02 01 06 53 <pid LE> 02 14 11 13`) in the decrypted OTA firmware; **v4 is the only unknown** (no firmware image, not in the miot-spec registry), so it can't be added until an owner reports the ID. All of Kettle gen 0 (v1–v7, Viomi included) advertises as `MiKettle`, which only identifies the family — the product ID tells the models apart.

## Markets, servers and latest firmware

Checked on 2026-12-18 by asking each Xiaomi cloud server for the latest firmware of every model (`/home/latest_version`). The table shows the version each server returned; `–` means that server has no firmware for the model.

- **The Mi Home app itself offers every model on every server:** the device plugin is the same everywhere, so it says nothing about where a kettle is sold.
- **Firmware is published per server, and the pattern follows the markets** in Xiaomi's product descriptions ("Hong Kong version", "Korea version", "distribution version", …). The "Market" column combines both. Whether a kettle gets firmware updates when its account is on a server without firmware for it hasn't been checked.
- The server is the region chosen in the Xiaomi Home app settings. Setup with **Sign in with Xiaomi account** searches all servers, so you don't need to know it.
- Singapore, India and Taiwan return the same firmware list, as do Europe, Russia and the US for most models. The `i2` server (a second European server) returned no firmware for any kettle and is left out.


### 1. Bluetooth, Standard Auth + `AA0x` service (supported)

| Model ID | Market | China | Europe | Russia | US | Singapore | India | Taiwan |
|---|---|---|---|---|---|---|---|---|
| `yunmi.kettle.v9` | China | `4.1.0_0024` | – | – | – | – | – | – |
| `yunmi.kettle.v10` | Hong Kong | – | – | – | – | `4.1.0_0003` | `4.1.0_0003` | `4.1.0_0003` |
| `yunmi.kettle.v11` | Korea | – | – | – | – | `4.1.0_0003` | `4.1.0_0003` | `4.1.0_0003` |
| `yunmi.kettle.v12` | Global (outside China) | – | `4.1.0_0003` | `4.1.0_0003` | `4.1.0_0003` | `4.1.0_0003` | `4.1.0_0003` | `4.1.0_0003` |

### 2. Bluetooth, Standard Auth + MIoT spec

| Model ID | Market | China | Europe | Russia | US | Singapore | India | Taiwan |
|---|---|---|---|---|---|---|---|---|
| `yunmi.kettle.v13` | China | `2.1.0_0030` | – | – | – | – | – | – |
| `yunmi.kettle.v14` | Global (outside China) | – | `2.1.0_0029` | `2.1.0_0029` | `2.1.0_0029` | `2.1.0_0029` | `2.1.0_0029` | `2.1.0_0029` |
| `yunmi.kettle.v15` | Korea | – | – | – | – | `2.1.0_0030` | `2.1.0_0030` | `2.1.0_0030` |
| `yunmi.kettle.v16` | Hong Kong | – | – | – | – | `2.1.0_0029` | `2.1.0_0029` | `2.1.0_0029` |

### 3. Bluetooth, legacy Mi login

| Model ID | Market | China | Europe | Russia | US | Singapore | India | Taiwan |
|---|---|---|---|---|---|---|---|---|
| `yunmi.kettle.v1` | China | `6.2.1.8` | – | – | – | – | – | – |
| `yunmi.kettle.v2` | International ("international version"; the China server has an older build) | `6.2.1.7` | `6.2.1.8` | `6.2.1.8` | – | `6.2.1.8` | `6.2.1.8` | `6.2.1.8` |
| `yunmi.kettle.v3` | Taiwan | `6.2.1.7` | – | – | – | `6.2.1.8` | `6.2.1.8` | `6.2.1.8` |
| `yunmi.kettle.v4` | unknown (no firmware published) | – | – | – | – | – | – | – |
| `yunmi.kettle.v5` | Korea | `6.2.1.7` | – | – | – | `6.2.1.8` | `6.2.1.8` | `6.2.1.8` |
| `yunmi.kettle.v6` | China (firmware only on the China server) | `6.2.1.7` | – | – | – | – | – | – |
| `yunmi.kettle.v7` | International ("international version"; firmware on the Europe, Russia and China servers) | `6.2.1.7` | `6.2.1.7` | `6.2.1.7` | – | – | – | – |

### 4. Wi-Fi (miIO / MIoT spec)

| Model ID | Market | China | Europe | Russia | US | Singapore | India | Taiwan |
|---|---|---|---|---|---|---|---|---|
| `yunmi.kettle.v19` | China | `2.2.7_0048` | – | – | – | – | – | – |
| `xiaomi.kettle.v20` | Europe ("EU version") | – | `2.2.7_0016` | `2.2.7_0016` | `2.2.7_0016` | `2.2.7_0016` | `2.2.7_0016` | `2.2.7_0016` |
| `xiaomi.kettle.v21` | Taiwan ("Taiwan version") | – | – | – | `2.2.7_0014` | `2.2.7_0014` | `2.2.7_0014` | `2.2.7_0014` |
| `xiaomi.kettle.ym3pro` | China | `1.1.3` | – | – | – | – | – | – |
| `xiaomi.kettle.mek01` | China | `2.2.7_0194` | – | – | – | – | – | – |
| `xiaomi.kettle.mek02` | Global (outside China) | – | `2.2.7_0073` | `2.2.7_0073` | `2.2.7_0073` | `2.2.7_0073` | `2.2.7_0073` | `2.2.7_0073` |
| `xiaomi.kettle.mek101` | China | `2.2.10_0040` | – | – | – | – | – | – |
| `xiaomi.kettle.mek21` | China | `2.2.10_0162` | – | – | – | – | – | – |
| `yunmi.kettle.r1` | China | `1.3.9` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` |
| `yunmi.kettle.r2` | China | `1.3.9` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` |
| `yunmi.kettle.r3` | China | `1.3.9` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` |
| `yunmi.kettle.r5` | International (English product name) | `1.3.9` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` |
| `yunmi.kettle.r7` | China | `1.3.9` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` | `1.3.0` |
| `morfun.kettle.mf809` | China | `2.0.4_0008` | – | – | – | – | – | – |
| `wxjzkj.kettle.lxj001` | China | `2.0.5_0027` | – | – | – | – | – | – |
| `wxjzkj.kettle.lxj002` | China | `2.0.5_0026` | – | – | – | – | – | – |
| `xptech.kettle.xp001` | China | `1.0.9` | – | – | – | – | – | – |

The Viomi `yunmi.kettle.r*` dispensers all report the same versions (1.3.9 in China, 1.3.0 elsewhere); that is most likely the firmware of their shared Wi-Fi module, not of the dispenser itself, so their server list doesn't indicate a market. Their market is taken from the product names.


---

## Pro gen 1 (v9–v12)

**Implemented by this integration.** Full details on the wiki: [BLE protocol](https://github.com/mirkokg/mi_kettle_pro/wiki/BLE-protocol).

Evidence: the Xiaomi Home plugins of v9, v10, v11 and v12 have byte-identical code. The firmware of all four (v9 4.1.0_0024; v10, v11, v12 4.1.0_0003, the last three from the Singapore server for v10 and v11) contains the same GATT service, Xiaomi Standard Auth and its model's advertised name. v10, v11 and v12 are the same build apart from the name (the v12 image also carries `MiKetv10`). The plugin's only model-specific code picks the privacy policy and licence text, and the product IDs below match Xiaomi's product pages.

- **Chip:** Telink TLSR8269, single chip (Bluetooth and heater control).
- **Advertising name:** `MiKetv9`, `MiKetv10`, `MiKetv11`, `MiKetv12`.
- **Login:** Xiaomi **Standard Auth** on the `FE95` service: control `0x0010`, data `0x0019`. Token (12 bytes) from the Xiaomi cloud or from binding (ECDH P-256, HKDF `mible-setup-info`); session login with HKDF `mible-login-info` and HMAC-SHA256 signatures.
- **Data service** `01344736-0000-1000-8000-262837236156`, not encrypted (the login only unlocks it):

| Characteristic | Access | Content |
|---|---|---|
| `AA01` | write (with response) | `[preset 0–4, warm mode]` |
| `AA02` | notify | 11-byte status: status, key, done, error, preset, current temperature °C, warm mode, keep-warm minutes (2 bytes LE), reboil, memory |
| `AA03` | read / notify | 10-byte preset table: for each of the 5 presets, temperature °C then keep-warm duration in half-hours (`t0 d0 t1 d1 …`) |
| `AA04` | write (with response) | 10-byte preset table (same layout) |
| `AA05` | write (with response) | `[memory, reboil]` |

- **Preset ranges:** the app offers 40–90 °C in 5 °C steps and 1–12 h in 0.5 h steps. The firmware checks neither: the `AA04` write handler (the same code in all four firmwares) copies the table as it is and sets the keep-warm limit to half-hours × 30 minutes, which it compares with the time kept warm as a 32-bit count of seconds. There is no other 12 h limit in the firmware. The integration allows 1 °C steps and up to 24 h (48 half-hours; the byte would allow 127.5 h). The app reads such a preset without complaint and writes it back unchanged when another preset changes.
- **Factory presets:** 40, 50, 70, 80, 90 °C, 12 h each, preset 2 active (table in the firmware, overridden by the saved settings at boot).
- **Device information** `180A`: `2A28` software revision and the usual model/serial/firmware strings.
- **OTA:** Telink OTA service `00010203-0405-0607-0809-0a0b0c0d1912`, characteristic `…2b12`.
- **Spec:** v9 has a minimal released MIoT spec (one property, `ble-keep-warm-time`, minutes 30–720). v10–v12 have none. The plugin doesn't use it.
- **Not possible over Bluetooth:** starting or stopping the boil; the kettle only reports it.

---

## Kettle gen 0 (v1–v7)

The original Mi Smart Kettle (YM-K1501) and the Viomi Smart Kettle. Supported as beta since 0.9.0 (v1, v2, v3, v5, v7). They use Xiaomi's **older login**. The data service has the same UUID and characteristic names as Pro gen 1, but different contents.

Evidence: the readable Xiaomi Home plugins (one shared by v1–v5, one by v6–v7; both speak the same protocol and differ only in the screen), [drndos/mikettle](https://github.com/drndos/mikettle), which implements the login for v2, [perseus177/ha-xiaomi-kettle-ble](https://github.com/perseus177/ha-xiaomi-kettle-ble), tested on a v1, and a decrypted flash dump of a real v2 (see below).

- **Chip:** Quintic/NXP **QN9022** (ARM Cortex-M0, external SPI flash), not the Telink of the Pro models. This matches the `FEE8` NXP-style OTA service below.
- **Advertising name:** `MiKettle` for **all** of v1–v7 (confirmed as an AD type 0x09 "MiKettle" in the decrypted OTA firmware of every model, the v6/v7 Viomi kettles included). The name is shared, so it only marks the family; the FE95 product ID tells the models apart. Each image also carries a plain `Viomi` string, but that is not the advertised name.
- **Firmware encryption — two separate layers:**
  - *At rest:* the SPI flash is encrypted with a key unique to each MCU and held inside the chip ([aleaksah's teardown](https://habr.com/ru/articles/663312/), [qn902x-dump](https://github.com/a-sakharov/qn902x-dump)); a dumped chip gives its decrypted contents.
  - *Cloud OTA `.bin`:* packed by the QN902x SDK's `qotapack` tool — a 2-byte format version (`0x0010`) then AES-128-ECB over the byte-reversed remainder (see [qotaunpack](https://github.com/ramikg/qotaunpack)). Yunmi shipped the SDK's **example key `11223344556677889900AABBCCDDEEFF`** unchanged, so every v1–v7 image decrypts (CRC-16/CCITT valid), which is how the advertised name and the product IDs above were recovered. This key is unrelated to the per-chip at-rest key.

The login stores the token: the first token a kettle sees is the one it accepts from then on. A kettle bound to Xiaomi Home only accepts that token; a reset kettle accepts a new one, which is how "Set up without Xiaomi account" binds it. The same applies after removing the kettle from Home Assistant: setting it up again needs the token from before (or a kettle reset); otherwise setup stops with "the kettle did not accept the token".

- **Login:** legacy Mi auth on the `FE95` service. The app writes `90 CA 85 DE` to the auth-init characteristic, then exchanges RC4-encrypted values derived from the token, the reversed MAC address and the **product ID** (see the table above; drndos uses 275, which is v2's product ID). The token comes from the Xiaomi cloud. There is no ECDH binding.
- **Data service** `01344736-0000-1000-8000-262837236156`:

| Characteristic | Access | Content |
|---|---|---|
| `AA01` | write | `[keep-warm type, temperature °C]` to set the keep-warm mode and temperature; `[0x03, 0/1]` to switch "Extended warm up" (keep warm after lifting) |
| `AA02` | notify | 12-byte status, see below |
| `AA04` | write | `[keep-warm time in half-hours]` (1 byte) |
| `AA05` | write | `[1 = do not boil again, 0 = off]` |

The app never reads `AA01`, `AA04` or `AA05`: every setting comes back in the `AA02` status. Writes are with response. Ranges in the app: keep-warm temperature 40–90 °C (v1–v5 in 5° steps, v6/v7 in 1° steps), keep-warm time 1–12 h (v6/v7 from 0.5 h).

`AA02` status (both plugins read the same bytes):

| Byte | Meaning |
|---|---|
| 0 | status (0 idle, 1 heating, 2 cooling down, 3 keeping warm; v6/v7 also 5 keeping warm and 4 error) |
| 1 | last button (1 boil, 2 keep warm, 255 none); not used by the apps |
| 2 | target reached (with status 2 the app shows keeping warm instead of cooling) |
| 3 | error: 1 heating error, 2 sensor error, 4 boil dry (v6/v7: a bitmask of these) |
| 4 | keep-warm temperature °C |
| 5 | current temperature °C |
| 6 | keep-warm type: 0 boil, then cool down to the temperature; 1 warm up to it without boiling |
| 7–8 | keep-warm time elapsed, minutes, little endian |
| 9 | "do not boil again" flag |
| 10 | keep-warm time setting, half-hours |
| 11 | "Extended warm up" (keep warm after lifting) |

Checked against both plugins (December 2026), beyond the table above:
- The v6/v7 plugin also knows status 4, shown as "Error", and decodes the error byte as a bitmask of the bits 1, 2 and 4, so several faults can show at once. The integration shows a code it doesn't know as `unknown` and keeps the value in `raw_code`.
- An 11-byte packet has no byte 11: the v1–v5 app then shows "Extended warm up" on, the v6/v7 app off. The integration reports it as unknown.
- Both apps show "Boiling" while heating from 98 °C (v1–v5 also at 100 °C in any state); the integration reports `heating`. Both show "Do not boil again" only when the keep-warm type is 0.
- On connect the plugins only enable `AA02` notifications and read the firmware version from `2A28`: no init writes, time sync, keepalive or polling. The integration reads the version from `FE95` `0004` instead and connects without it if a kettle doesn't have it.

- **OTA:** Xiaomi/NXP-style OTA service `FEE8`, characteristics `003784CF-F7E3-55B4-6C4C-9FD140100A16` and `013784CF-…`.
- **Firmware check (December 2026, decrypted OTA images of v1, v2, v3, v5, v6, v7; v1–v5 and v6/v7 share their Bluetooth code):** there is **no Bluetooth command that starts or stops heating**. Every write first checks the login flag and then only stores settings and saves them to flash; none of them reaches the heater output or the kettle's own state machine. The keep-warm mode is entered only by the kettle's button or after a boil, so a write can't make an idle kettle heat either. `AA01` accepts only type 0, 1 (temperature clamped to 40–90 °C) and 3 ("Extended warm up"); any other type is refused with ATT error 0x82. `AA04` is clamped to 24 half-hours, so **12 h is a firmware limit** on these kettles (unlike v9–v12). The characteristics are named in the firmware `AA01` YM_SetUp, `AA04` YM_SETUP_TIME, `AA05` YM_WORK_MODE and `AA03` Usr_info. `AA03` is writable but undocumented: its handler is in the chip's ROM and does nothing the apps use, so the integration leaves it alone.
- **In this integration:** `kettle_legacy.py`. No presets: one keep-warm temperature and duration. There is no command to start heating.

---

## Pro gen 2 (v13–v16)

Same name and look as Pro gen 1, new electronics (Telink TLSR8251, 2022 and later). Supported as beta since 0.9.0 (`kettle_spec.py`). The kettle has **no `AA0x` data service**; everything goes through MIoT spec properties.

Evidence: v13 (2.1.0_0030) and v14 (2.1.0_0029) firmware: Standard Auth labels and P-256 constants present, no `AA01`–`AA05` characteristic table, spec property handling, advertised name `MiKetv13` in both. The released MIoT specs of v13–v16. The v13–v16 plugins (the same project for all four; v15's bundle is identical to v14's), which read and write the same 17 properties.

- **Login:** Xiaomi **Standard Auth**, like Pro gen 1 (the firmware has `mible-setup-info`, `mible-login-info` and the P-256 constants). This integration's login and binding code should work unchanged.
- **Transport for properties:** Xiaomi "BLE spec v2", taken from the Xiaomi Home app (Android) and matching what [opravdin/hass-yunmi-kettle-ble](https://github.com/opravdin/hass-yunmi-kettle-ble) captured from a real v14. What the real kettle adds:
  - Before the login the app writes `A4` to `0x0010`; the kettle then sends `00 00 04 <n> …` frames on `0x0019` that the app echoes back as `00 00 05 <n> …`. Without this the kettle doesn't send its full state.
  - After that, the kettle's login replies come as single frames `00 00 02 0D <random>` and `00 00 02 0C <signature>`, acknowledged with `00 00 03 00`, instead of the parcel transfer.
  - Short replies and change notifications also come as single frames `00 00 02 00 <seq u16> <ciphertext>` on `0x001B`, acknowledged with `00 00 03 00`.
  - Through an ESPHome proxy a large get response doesn't arrive, so the properties are read one per request.
  - **Characteristics** on the `FE95` service: `0x001A` for writes (write without response) and `0x001B` for notifications. The app treats a device as spec-capable when both exist after login, then enables notifications on `0x001B` and `0x001A`. Responses can arrive on either.
  - **Encryption:** the 64-byte session key from the Standard Auth login (HKDF `mible-login-info`), the same one this integration already derives:

    | Bytes | Use |
    |---|---|
    | 0–15 | device→app AES key |
    | 16–31 | app→device AES key |
    | 32–35 | device→app IV |
    | 36–39 | app→device IV |

    Each message is AES-CCM with a 4-byte MIC and no AAD. The nonce is `IV(4) ‖ 00 00 00 00 ‖ seq (u16 LE) ‖ seq high word (u16 LE)`, and the message is sent as `seq (u16 LE) ‖ ciphertext ‖ MIC`. Counters start at 0 after every login; the high word increments when bit 15 of the 16-bit counter flips.
  - **Framing:** the same parcel scheme as the login. A control packet `00 00 00 00 <frame count u16>` comes first. The receiver answers `00 00 01 01` (ready), the frames follow as `seq (u16, from 1) ‖ chunk`, and the receiver confirms with `00 00 01 00` (all received) or `00 00 01 05 <missing seq…>`. Chunks are 18 bytes, or MTU − 5 after an MTU exchange. No CRC.
  - **Spec frame** (plaintext, little endian): `u16 (version << 12 | frame length) ‖ tid (u16) ‖ opcode (u8) ‖ body`. The app sends version 2; tid counts from 1. Values are written as `u16 (type << 12 | byte length) ‖ value`, with types bool 0, uint8 1, int8 2, uint16 3, int16 4, uint32 5, int32 6, uint64 7, int64 8, float 9, string 10. In requests `siid` is u8 and `piid` u16; in responses from a version 1 device `piid` is u8.

    | Opcode | Direction | Body |
    |---|---|---|
    | `0x00` | set properties | `count u8`, then per property `siid u8, piid u16, type/len u16, value` |
    | `0x01` | set response | `count u8`, then per property `siid, piid, status u16` |
    | `0x02` | get properties | `count u8`, then per property `siid u8, piid u16` |
    | `0x03` | get response | `count u8`, then per property `siid, piid, status u16`, followed by `type/len, value` when status is 0 |
    | `0x04` | properties changed (notification) | `count u8`, then per property `siid, piid, type/len, value` |
    | `0x05` | action | `siid u8, aiid u8, count u8`, then per argument `piid u16, type/len, value` |
    | `0x06` | action response | `code u16`, then optional results |
    | `0x07` | event | `siid u8, eiid, count u8`, then per argument `piid, type/len, value` |
    | `0xF0` | protocol version | request `05 20 <tid> F0`; the version is in the header of the reply. The app refuses devices above version 2. |
- **Properties** (spec `urn:miot-spec-v2:device:kettle:0000A009:yunmi-v13:1`, same for v14–v16 except the durations):

| siid.piid | Name | Type | Access | Values |
|---|---|---|---|---|
| 2.1 | system-status | uint8 | read, notify | 0 standby, 1 heating, 2 boil and keep warm, 3 heat to set temperature and keep warm, 4 cooling, 5 abnormal |
| 2.2 | err-state | uint8 | read, notify | 1 heating failure, 2 temperature sensor failure, 4 dry boil |
| 3.1 | insulation-mode | uint8 | read, notify, write | spec: 0 keep warm after boiling, 1 without boiling. The app uses it as the switch "Automatic heat preservation after boiling" (1 = on) |
| 3.2 | insulation-switch | bool | read, notify, write | spec: keep warm on/off. The app uses it as "Remember keep warm temperature after lifting kettle" |
| 3.3 | insulation-gear | uint8 | read, notify (writable in practice) | active preset 0–4 |
| 3.5 | keep-warn-time | uint16 | read, notify | seconds, 0–43200 |
| 3.6 | water-temp | uint8 | read, notify | °C |
| 5.1–5.5 | level-one … level-five | uint8 | read, notify, write | preset temperatures °C |
| 5.6–5.10 | duration-one … duration-five | uint8 1–24 (half-hours) on all four models | read, notify, write | preset durations. The v14–v16 spec says uint16 minutes, but the app writes half-hours for every model and a real v14 reports a byte |

How the app shows the status: 1 and 2 as heating (boiling from 98 °C), 3 as keeping warm (with the time from 3.5), 4 as cooling down. There is no action and no writable property that starts heating.

What the plugins do (checked against all four, December 2026):
- They don't use GATT directly but the Xiaomi Home app's spec API (`getPropertiesValue` / `setPropertiesValue`), so the framing and the login can't be checked against them.
- Writes use uint8 for every property (bool for 3.2) on every model, durations as half-hours. The integration writes the same types.
- On connect they subscribe to property changes through the app (`subscribeMessages`), read the 17 properties in one batch, then rely on change notifications: no polling, keepalive or time sync. Whether the subscription sends anything to the kettle isn't visible in the plugin; the integration doesn't send one.
- App ranges: preset temperature 40–90 °C in 5 °C steps, duration 0.5–12 h in 0.5 h steps. The app refuses two presets with the same temperature, and shows an error when a write fails. The integration allows 1 °C steps, keeps the 12 h limit (the v13–v16 firmware wasn't checked) and only notices a failed write when the kettle doesn't echo the new value.

- **In this integration:** the same entities as Pro gen 1, without the reboil switch. Discovery name `MiKetv13` (all four models), product IDs 6153, 6735, 6736, 6737.

- **Known gap:** the login sends the app signature as one 34-byte packet, which needs an ATT MTU of at least 37. Pro gen 1 sends it as two 20-byte parcels. Home Assistant's usual Bluetooth adapters and proxies negotiate a larger MTU, and the code this comes from worked on a real v14.

---

## Wi-Fi kettles (Kettle 2 Pro and 3 Pro)

`yunmi.kettle.v19` (Mi Smart Kettle 2 Pro, China), `xiaomi.kettle.v20` (Xiaomi Smart Kettle 2 Pro, EU), `xiaomi.kettle.v21` (Taiwan) and `xiaomi.kettle.ym3pro` (Mijia Constant Temperature Kettle 3 Pro). **Beta**, not yet tested on a real kettle. Driver: `kettle_wifi.py` over `miio.py`.

They connect over Wi-Fi and speak MIoT spec over Xiaomi's miIO protocol: UDP port 54321 on the home network, encrypted with the device token (32 hexadecimal characters). The integration talks to them directly by IP address, without the Xiaomi cloud.

**Local control:** the firmware of all four models (v19 2.2.7_0048, v20 2.2.7_0016, v21 2.2.7_0014: ESP32, Xiaomi `miot-esp32-sdk` 2.2.7; ym3pro 1.1.3: Xiaomi `lx4` module) has the local miIO handshake and handles `get_properties`, `set_properties` and `action` from the network. From the network it refuses only firmware updates and factory resets. The Xiaomi Home plugins themselves use the cloud for everything.

**No push:** the kettle reports changes only to the cloud, so the integration polls: status every 5 seconds, settings every minute.

Spec (from the firmware's handler names for v19–v21, the Xiaomi Home plugins and the published specs):

| Service | Properties | Actions / events |
|---|---|---|
| 2 kettle | 2.1 status (0 idle, 1 heating, 2 boiling, 3 cooling down, 4 keep warm), 2.2 fault (bit 0 E1 sensor, bit 1 E2 heating), 2.3 temperature, 2.4 target-temperature (40–90 °C, 99 = boil), 2.5 auto-keep-warm, 2.6 keep-warm-temperature, 2.7 on (v20, v21, ym3pro) | |
| 3 function | 3.1 keep-warm-time (60–1440 min), 3.2 custom-knob-temp (Kettle 2 Pro), 3.4 lift-remember-temp, 3.5 boiling-reminder, 3.6 keep-warm-reminder, 3.7 kettle-lifting, 3.8 extended-mode (Kettle 2 Pro), 3.10 warming-time, 3.11 target-mode, 3.12 heat-mode, 3.13 boil-mode (Kettle 2 Pro) | action 3.1 stop-work; events start-heating, start-boiling, boiling-complete, start-keep-warm, keep-warm-complete, fault-happen, boiling-reminder, keep-warm-reminder |
| 4 knob-setting | 4.1 knob-sequence, 4.2–4.7 knob-one … knob-six | |
| 5 local-timing | 5.1 scene-sequence, 5.2–5.6 scene-one … scene-five (drink reminders) | action push-water-reminder; event drink-notify |
| 6 no-disturb | 6.1 no-disturb | |
| 7 extend-mode (ym3pro) | 7.1 extend-mode-sequence, 7.2–7.7 extend-mode-one … six | |

The v19–v21 firmware also has handlers for 3.3 and 3.9, which are not in the spec and not used by the app. Their format is unknown, so the integration leaves them alone.

**Starting:** there is no start command. The app writes the program in one `set_properties` request: 2.4 target temperature, 2.5 keep warm, 2.6 keep-warm temperature, 3.1 keep-warm time and 3.11 target mode, plus the stored preset (3.12 or 3.13) when the kettle has one. Target mode is 0 Heat and 1 Boil on the Kettle 2 Pro; 3 Heat on the Kettle 3 Pro, which boils in Heat mode at 99 °C. Custom modes are 10 + their place in the list. The integration does the same. **Stopping** is action 3.1.

**Stored strings:**

| Property | Format | Example |
|---|---|---|
| 3.12 heat-mode, 3.13 boil-mode | `temp,keepWarm,warmTemp,warmMinutes` | `70,1,45,1440` |
| 3.8 extended-mode (Kettle 2 Pro) | modes joined by `_`, each `name,temp,keepWarm,warmTemp,warmMinutes` | `Tea,85,1,70,120_Milk,99,1,45,60` |
| 7.2–7.7 (Kettle 3 Pro) | `base64(name),temp,keepWarm,warmTemp,warmMinutes`; 7.1 lists the used slots in order | `5rip5rC0,45,1,45,1440`, `1,2,3,0,0,0` |
| 4.2–4.7 knob presets | `name,boilFirst,warmTemp,warmMinutes` (Kettle 3 Pro: name in base64) | `Milk,1,45,1440` |
| 5.2–5.6 drink reminders | `HHMM,HHMM,intervalMinutes,enabled`, in China time (UTC+8) | `0900,2100,60,1` |

## Other kettle-type devices

All Wi-Fi, all MIoT spec (or miIO) devices; listed for completeness:

- **`xiaomi.kettle.mek01`, `mek02`, `mek101`, `mek21`:** 5 L electric hot water dispensers / thermo pots. Service 2 `kettle` with status, mode, fault, temperatures, boiling point, dechlorination, rapid cooling, water level; actions start-cook, cancel-cooking; child lock, alarm, screen.
- **`yunmi.kettle.r1`, `r2`, `r3`, `r5`, `r7`:** Viomi instant hot water dispensers (miIO; r7 on ESP32 with spec). Temperature, target temperature, mode, TDS; r7 adds UV, child lock, drink reminder.
- **`morfun.kettle.mf809`:** instant tea bar: status, on, mode, temperatures, water level, TDS, dispensing.
- **`wxjzkj.kettle.lxj001`, `lxj002`:** tea stoves: status, on, target temperature, temperature, water modes, disinfection.
- **`xptech.kettle.xp001`:** kettle with water level, reservation, dispensing.

## Adding support for another model

1. Confirm the family with the table above (model ID, Bluetooth name, firmware version).
2. Add the model to `models.py` with its family and product ID (and its Bluetooth name, if it has its own). The family decides the driver: `mi_kettle_pro_ble.py` (Pro gen 1), `kettle_spec.py` (Pro gen 2), `kettle_legacy.py` (Kettle gen 0) or `kettle_wifi.py` (Wi-Fi).
3. Test with a real kettle and add it to the README.
