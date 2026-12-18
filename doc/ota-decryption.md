# Decrypting the Mi/Viomi kettle (QN902x) OTA firmware

The older Bluetooth kettles — Mi Smart Kettle and Viomi Smart Kettle,
`yunmi.kettle.v1`–`v7` — run on an **NXP/Quintic QN902x** SoC (QN9022, ARM
Cortex-M0 with external SPI flash). Their cloud firmware update files
(`*_upd_yunmi.kettle.vN.bin`) are encrypted. This note documents the format so
the images can be read for interoperability — identifying a model's advertised
name and MiBeacon product ID so it can be supported here.

It describes the method only. No Xiaomi firmware, decrypted or encrypted, is
stored in this repository.

## Two independent encryption layers

Do not confuse them:

1. **At rest, inside the chip.** The QN902x decrypts its SPI flash transparently
   with a key that is unique to each MCU and held inside the chip. You cannot
   read this key, and it is not in any image. The only way to get the plaintext
   flash is to dump it through the running MCU (see
   [aleaksah's teardown](https://habr.com/ru/articles/663312/) and
   [a-sakharov/qn902x-dump](https://github.com/a-sakharov/qn902x-dump)). This
   layer is **not** what the OTA files use.

2. **The cloud OTA file.** The update `.bin` downloaded from Xiaomi's servers is
   packed by the QN902x SDK's `qotapack` tool (QBlue SDK; see NXP
   **UM10994**, *QN902x OTA Programming Guide*). This is the layer below.

## OTA file format (qotapack)

```
offset 0   u16  format version         little-endian, 0x0010
offset 2   ..   AES-128 ciphertext     to end of file
```

The ciphertext decrypts to a 16-byte header followed by the firmware:

```
offset 0   u16  firmware version
offset 2   u16  data size              payload length in bytes
offset 4   u16  crc                    CRC-16/CCITT (poly 0x1021, init 0x0000) over the payload
offset 6   10B  padding
offset 16  ..   firmware payload
```

### The cipher (the non-obvious part)

`qotapack --encrypt` does **not** run plain AES-ECB over the file. It:

1. takes the ciphertext region (everything after the 2-byte version),
2. reverses the whole byte string,
3. AES-128-**ECB** with the key **reversed**,
4. reverses the result back.

So a straight `openssl enc -aes-128-ecb` will not work — the whole-stream
reversal is why the ECB block structure is invisible in the file as stored, and
why it looks like a stream cipher. The reference implementation is
[ramikg/qotaunpack](https://github.com/ramikg/qotaunpack); the core is:

```python
def decrypt(key, ciphertext):
    cipher = AES.new(key[::-1], AES.MODE_ECB)
    return cipher.encrypt(ciphertext[::-1])[::-1]
```

### The key

`qotapack` takes the AES-128 key on the command line, and the device stores the
same key (passed to `otas_init()` in the firmware). **Yunmi shipped the SDK's
published example key unchanged:**

```
11223344556677889900AABBCCDDEEFF
```

With it, every `v1`–`v7` image decrypts and the CRC-16 checks out. Decrypt with:

```bash
python qotaunpack.py --key=11223344556677889900AABBCCDDEEFF \
    --from=xxxx_upd_yunmi.kettle.v6.bin --to=v6.decrypted.bin --remove-header
```

## What the decrypted images tell us

- **Advertised name.** Every v1–v7 image contains the BLE advertisement record
  `09 09 "MiKettle"` (AD type 0x09, Complete Local Name). So all of them,
  Viomi included, advertise as `MiKettle`. (Each image also has a plain `Viomi`
  string, which is a brand label, not the advertised name.)
- **MiBeacon product ID.** The FE95 advertisement is built from a fixed template
  in the firmware:

  ```
  02 01 06 53 <product-id u16 LE> 02 14 11 13
  ```

  Reading that field gives: v2 275, v3 395, v5 738, **v6 887**, v7 1116
  (v1 131 uses an older template). This is how `v6` was identified and added.

## Limits

- **v4** is a real model (it shares the v1–v5 plugin), but Xiaomi does not
  publish a v4 device image: `/home/latest_version` returns no firmware URL for
  `yunmi.kettle.v4` in any region (global, DE, SG, US), unlike v1–v3 and v5–v7.
  The only v4 artifact is the shared v1–v5 Mi Home UI plugin, which carries no
  product ID. So v4's product ID can't be recovered this way — it needs a report
  from a real device's advertisement.
- **v8** is not a product: Xiaomi's registry lists it as an empty entry (no
  plugin, no firmware) — a reserved/abandoned number between the last QN902x
  kettle (v7) and the first Telink Pro (v9).
- The product ID is **not** in the per-chip at-rest flash dump; it is in the
  cloud OTA image (above) and in Xiaomi's device database.

## Credits

- [ramikg/qotaunpack](https://github.com/ramikg/qotaunpack) — qotapack image format and AES scheme.
- [aleaksah](https://habr.com/ru/articles/663312/) and [a-sakharov/qn902x-dump](https://github.com/a-sakharov/qn902x-dump) — QN902x flash dumping and the at-rest encryption.
- NXP **UM10994**, *QN902x OTA Programming Guide* — `qotapack`, `otas_init()`, the AES-128 option.
