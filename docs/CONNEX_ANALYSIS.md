# What the ConneX app knows about the R990BT

Findings from a static analysis of the EDIFIER ConneX Android app (`com.edifier.edifierconnex`), done to understand how the app talks to the R990BT. No app code is included in this repository; only the facts below.

## Capabilities

The speaker answers query `0xD8` with a capability payload, and ConneX decides which features to show from it, not from the model name. The R990BT (firmware 1.0.2) returns 22 bytes:

```text
00 00 01 02 01 01 01 00 00 00 01 01 0A 0F 01 00 00 22 00 03 00 00
```

| Byte | Value | Meaning in ConneX |
|---|---|---|
| b1 | `00` | No battery display |
| b2 | `01` | Name can be read |
| b3 | `02` | Name can be changed, up to 30 characters |
| b4 | `01` | Classic Bluetooth address can be read |
| b5 | `01` | Firmware version can be read |
| b6 | `01` | Can disconnect Bluetooth audio (A2DP) |
| b7 | `00` | No re-pairing command |
| b8 | `00` | **No "auto shutdown without audio" setting** |
| b9 | `00` | No sleep timer |
| b10 | `01` | Can be powered off |
| b11 | `01` | Shows the user manual |
| b12 | `0A` | Firmware update over BLE, on Android and iOS |
| b13 | `0F` | EQ profile 15 |
| b14 | `01` | UI skin 1 |
| b17 | `22` | Prompt tone on/off; factory reset |
| b19 | `03` | Input switching; volume |
| b20, b21 | `00` | None of the extra features those bytes flag |

The "saving mode" setting lives in byte 23 of the payload. The R990BT payload ends at byte 21, so the speaker does not offer it; querying it (`0xB1`) gets no reply.

## EQ presets

EQ profile 15 has three presets. ConneX lists them in this order:

| Value | Preset |
|---|---|
| `00` | Music |
| `02` | Movie |
| `01` | Game |

## Commands relevant to the R990BT

| Opcode | Purpose | Status |
|---|---|---|
| `0x61` / `0x62` | Input query / set | Verified |
| `0x66` / `0x67` | Volume query / set | Verified |
| `0xD5` / `0xC4` | EQ preset query / set | Verified |
| `0xC9` / `0xCA` | Name query / set | Query verified; set implemented |
| `0xC6` | Firmware version | Verified |
| `0xCE` | Power off | Verified |
| `0xF9` / `0xFA` | Prompt tone on/off query / set | Implemented, from ConneX |
| `0x86` / `0x87` | Multi prompt tone query / set | Not used: the R990BT does not flag it |
| `0xCD` | Disconnect Bluetooth audio | Verified: leaves the speaker in pairing mode |
| `0xC8` | `mac_query` | Returns the 6-byte Classic Bluetooth (A2DP) address, which differs from the BLE address. Confirmed by probing |
| `0xC7` | `clear_pairing_record` | NOT a query: clears the speaker's pairing record. Do not send it casually |
| `0xCB`, `0xD1` | Drop the BLE control link when sent with no payload | Discovered by probing; the speaker reconnects on its own. Not probed by default |
| `0xF0` / `0xF1` | `tap_query` / `tap_set` (control-setting bus) | Payload byte 0 selects the sub-setting; a probe saw sub-setting `0x87` (`tip_beep`) = `0`. `0xF1` writes. Most sub-settings are headphone features |

### Custom EQ: the firmware exposes it (contradicts the ConneX UI)

Probing the R990BT, `custom_eq_query` (`0x43`) replies with 26 bytes:
`02 06` followed by 24 zeros. Decoded with ConneX's `getBasicFreqByEqIndex`,
this is EQ type 2: **6 bands of 4 bytes each** (`band index`, `freq` high,
`freq` low, `gain`), currently all flat. So the speaker's DSP command surface
has a 6-band parametric custom EQ, even though the ConneX UI for this model
only offers the three fixed presets (Music/Movie/Game).

The write side exists too: `custom_eq_set` (`0x44`) sets one band live, and
`custom_eq_switch` (`0x46`) saves/activates a full custom EQ (band data + a
date stamp + a UTF-8 name). **Confirmed on hardware:** sending custom_eq_set
(`0x44`) per band changes the sound (each band ACKs with `01`), so the DSP
applies it. Reselecting a preset with eq_set (`0xC4`) restores normal sound.

**Band format.** The query (`0x43`) and each set (`0x44`) use 4-byte bands:
`band index`, `frequency` (2 bytes, big-endian Hz), `gain`. The R990BT stores
the frequency per band (unset until written; ConneX reads it from the speaker
and has no defaults for this model), so it is configurable. This project uses
60 / 150 / 400 / 1000 / 4000 / 12000 Hz. Writing a band via `0x44` takes
effect live; reselecting a preset via `0xC4` leaves custom mode.

**Gain encoding.** For EQ type 2 (the first byte of the `0x43` reply on the
R990BT) ConneX labels the gain as `(value - 6) / 2` dB: the byte is a slider
step from 0 to 12, **6 is 0 dB**, each step is 0.5 dB, so the range is
**-3 to +3 dB** (`DiyAdtAbstract.getProgressTxt`; M60/M90 projects report the
same range). It is not a signed dB value. Versions 1.2 and 1.3 of this app got
this wrong: negative gains went out as `0xFF`-like bytes, far out of range,
which the speaker turns into distortion, and "flat" (all `00`) was really
-3 dB on every band. Fixed in 1.4.

**Bonus opcodes seen as notifications:** `0x01` `song_name_query` and `0x02`
`singer_name_query` carry the currently playing track title and artist (UTF-8),
pushed by the speaker over A2DP.

**Playback control.** `0xC2` (`avrcp_set`) with one byte passes AVRCP commands
to the device playing over Bluetooth: `00` play, `01` pause, `04` next, `05`
previous (ConneX's `MusicBarHandler`). The speaker sends no state back for it;
`0xC3` (`a2dp_query`, also pushed) reads `0D` while audio streams and `03` when
paused, which is how the app picks play or pause.

Also confirmed readable: `time_off_query` (`0xD3`) = `00 00` (internal sleep
timer, off). Not implemented on this unit (no reply): `bass_sound_level_query`,
`d2dp_volume_query`, `auto_shutdown_without_audio_query`, `device_state_query`,
`led_state_query`.

### Full opcode dictionary

The complete command table was recovered from ConneX (`CommandIndex`) and is stored in `edifier_ctl/opcodes.py` (179 opcodes with their names). Names ending in `_query` read state; the rest write, pair, update firmware, log or reset. Only a subset applies to the R990BT. This is what lets the `probe` command send read-only opcodes exclusively, and it corrected two earlier guesses: `0xC7` is `clear_pairing_record` (not a status read) and `0xC8` is `mac_query`.
| `0x07` | Factory reset | Not used, on purpose |
| `0x10` / `0x11` | Firmware update (see below) | Not used, on purpose |
| `0x12` | Not sent or handled anywhere in ConneX | Unknown |

## Auto-mute and standby

ConneX has no setting that controls the speaker's auto-mute. The related features it knows about (auto shutdown without audio, saving mode, sleep timer) are all reported as unsupported by the R990BT. The behaviour is fixed in firmware.

## Firmware updates

The R990BT declares firmware update over BLE. ConneX asks Edifier's server whether an update exists for the product, using the signed-in user's token, and downloads the image if there is one. Whether an update for the R990BT exists can only be seen in the app itself.

### Hardware variants and latest firmware

ConneX ships an encrypted product table (`assets/products_release.json`, AES-256-CBC). Decrypted, it lists three R990BT hardware variants, told apart by the UUID the speaker advertises:

| `id` | Model | Advertised UUID | `LastFirmwareVersion` |
|---|---|---|---|
| 365 | R990BT | `0000d300-...` | `1.0.2` |
| 10010 | R990BT (optimized rev.) | `00007703-...` | `1.0.6` |
| 10021 | R990BT (2026 rev.) | `00008b03-...` | (none yet) |

The unit this project was verified on advertises `0000d300-...`, so it is `id` 365, whose latest firmware is **1.0.2** — the version already installed. The `1.0.6` build is for a different hardware revision (advertised UUID `7703`) and does not apply; ConneX will not offer it because the unit identifies with a different UUID. `IsFirmwareUpdate` is true for all three, so the speaker accepts OTA; there is simply nothing newer for this variant. All three report an empty `ProductId`/`VendorId`; the API's `product_id` is the numeric `id` (365 for this unit).

### Where the firmware file comes from

The version check is `GET /home/api/v1/ota-upgrade` on Edifier's app host (e.g. `foreign-app.edifier.com`), with `product_id`, `os`, `mac`, `current_version`, `app_version`, `lang_code`, a `timestamp`, and a `sign` (MD5 of the sorted `key=value` string plus a fixed key embedded in the app). It also carries the account token in `Authorization` (empty when signed out). The response (`FirmwareVersionBeanNew`) includes `FirmwareLinkUrl`, a full URL that `OkHttpOtaUtils.downloadOTAFile` fetches verbatim — there is no fixed firmware host hardcoded in the app. Edifier's own assets (product images, provider storage) sit on `edifier-us-app.s3.us-east-2.amazonaws.com` and `edifier-provider-oss.edifier.com`, so the firmware is most likely served from one of those buckets, but the exact URL is decided per request by the server and is not knowable from the app alone.

### Update protocol (from the decompiled app, not tested)

ConneX's `CommandManager.setOtaReady` / `setOtaStart` and `OtaHelper.handleOta` show the flow:

1. **`0x10` "OTA ready"**, sent by the app. Payload: firmware file size (4 bytes, big-endian), target version (3 bytes, e.g. `01 00 03`), maximum packet size (2 bytes; ConneX uses 512). Firmwares split into MCU and Bluetooth parts add a flag byte `01` and both part sizes (4 + 4 bytes), 18 bytes in total. If the speaker doesn't answer, the app resends it up to three times.
2. **`0x11` from the speaker** asks for data: byte 0 is a status, bytes 1-2 the number of bytes wanted. Status `00` means "send the next block", `02` "resend the last one", `07`-`0A` refer to the MCU or Bluetooth part of a split image and are not treated as errors; anything else is an error and the app aborts.
3. **`0x11` from the app** carries the data: status echoed, a "last block" flag (`01` on the final one), then the bytes.
4. After the last block the speaker verifies the image and restarts; the app waits for it to reconnect and reads the version (`0xC6`) to confirm.

There is no command to cancel an update: the app only resets its own state. A `0x10` with made-up values would announce a file that never arrives; what the firmware does then (time out and resume, or stay waiting until it is powered off) is not visible from the app.

