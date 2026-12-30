---
title: RFID Format & Reader Design
---

# RFID Format & Reader Design

The Snapmaker U1 automatically detects filament properties by reading RFID tags
on spools. Tags are read when filament is loaded into the feeder, and the data
clears when filament is removed.

**Firmware Support:**
- **Original:** Mifare Classic 1K with Snapmaker proprietary format
- **Extended:** Supports Custom Tags via OpenSpool, OpenRFID, or External Readers

For the OpenSpool payload format and field reference, see
[OpenSpool Format Design](openspool.md).

## Readers

What each detection system or hardware reader can identify.

| Reader | Author | Hardware | Snapmaker | OpenSpool | Bambu | Creality | Anycubic | Elegoo | Qidi | OpenTag3D | TigerTag | SpoolEase | SpoolLink | Support |
|--------|--------|----------|-----------|-----------|-------|----------|----------|--------|------|-----------|----------|-----------|-----------|---------|
| Snapmaker (built-in, default) | [Snapmaker](https://github.com/Snapmaker) | Internal | ✅ | ✅ | – | – | – | – | – | - | – | – | ✅ | — |
| [OpenRFID](https://github.com/suchmememanyskill/OpenRFID) | [suchmememanyskill](https://github.com/suchmememanyskill) | Internal | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ | — |
| External - wasikuss: [snapmaker-u1-remote-rfid-reader](https://github.com/wasikuss/snapmaker-u1-remote-rfid-reader) | [wasikuss](https://github.com/wasikuss) | External — ESP32-C3 + PN532 | – | ✅ | – | – | – | - | – | – | – | – | – | — |
| External - baze: [snapmaker-u1-drybox-nfc-reader](https://gitlab.com/baze/snapmaker-u1-drybox-nfc-reader) | [baze](https://gitlab.com/baze) | External — ESP32-C3 + PN532, browser-flashable, [printable case](https://www.printables.com/model/1637071-remote-nfc-rfid-reader-for-snapmaker-u1) | – | ✅ | – | – | - | – | – | – | – | – | ✅ | — |

**Notes:**

- **SpoolLink** means the reader reports a tag's UID to the printer even when
  it can't parse the tag's contents (unknown format, encrypted, or blank), so
  the spool can still be resolved by [SpoolLink](../spoolman.md#apps) UID
  linking.
- Bambu and Creality require providing encryption keys (see
  [Bambu / Creality Spool Configuration](#enabling-openrfid) below).
- External readers sit outside the printer — for example on a drybox — and
  push tags to the U1 over the network. To use one, set the RFID Detection
  System to **External**. Licences: wasikuss MIT, baze CC BY-NC 4.0.

## Apps

Community apps that create and write filament tags. The quickest way to write
a tag is PrintTag-Web: open it in Chrome on Android, enter the filament
details, and tap an NTAG215/216 tag to the phone. Any app that writes NDEF
with JSON (MIME type `application/json`) also works.

| App | Author | Platform | Reads | Writes | Vendor Tags | Source | Support |
|-----|--------|----------|-------|--------|--------------|--------|---------|
| [U1-RFID](https://github.com/DnG-Crafts/U1-RFID) | [DnG-Crafts](https://github.com/DnG-Crafts) | Android ([Google Play](https://play.google.com/store/apps/details?id=dngsoftware.u1rfid)) | OpenSpool | OpenSpool, including all U1 extended fields | – | [GitHub](https://github.com/DnG-Crafts/U1-RFID) (source) | — |
| [SpoolPainter](https://github.com/ni4223/SpoolPainter) | [ni4223](https://github.com/ni4223) | Android ([Google Play](https://play.google.com/store/apps/details?id=com.spoolpainter.app)) | OpenSpool | OpenSpool | Bambu, Snapmaker, QIDI, Anycubic, Elegoo, Creality | [GitHub](https://github.com/ni4223/SpoolPainter) (GPL-3.0) | [![Polymaker](https://img.shields.io/badge/Polymaker-108474?logo=shopify&logoColor=white)](https://shop.polymaker.com/NI42)<br>[![US](https://img.shields.io/badge/Snapmaker%20US-00B2E3?logo=shopify&logoColor=white)](https://snapmaker-us.myshopify.com?ref=ni42) [![EU](https://img.shields.io/badge/Snapmaker%20EU-00B2E3?logo=shopify&logoColor=white)](https://snapmaker-eu.myshopify.com?ref=ni42) [![Global](https://img.shields.io/badge/Snapmaker%20Global-00B2E3?logo=shopify&logoColor=white)](https://test-snapmaker.myshopify.com?ref=ni42)<br>Snapmaker Referral Code: `ni42` |
| [SpoolKid](https://github.com/marko-p/SpoolKid) | [Marco](https://github.com/marko-p) | iOS ([TestFlight beta](https://testflight.apple.com/join/Y4BmejQk); build from source) | OpenSpool, OpenTag3D, ELEGOO, Anycubic ACE; UID-only for Mifare Classic and unrecognized tags | OpenSpool, OpenTag3D, ELEGOO, Anycubic ACE | ELEGOO, OpenTag3D, Anycubic ACE | [GitHub](https://github.com/marko-p/SpoolKid) (AGPL-3.0) | [![Ko-fi](https://img.shields.io/badge/Ko--fi-FF5E5B?logo=kofi&logoColor=white)](https://ko-fi.com/spoolkid) [![Sponsor](https://img.shields.io/badge/Sponsor-EA4AAA?logo=githubsponsors&logoColor=white)](https://github.com/sponsors/marko-p) |
| [OpenSpool app](https://github.com/spuder/OpenSpoolMobile) | [spuder](https://github.com/spuder) | Android, iOS | OpenSpool (basic fields) | OpenSpool (basic fields) | – | [GitHub](https://github.com/spuder/OpenSpoolMobile) (source) | [![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://www.buymeacoffee.com/openspool) |
| [PrintTag-Web](https://printtag-web.pages.dev) | [paxx12](https://github.com/paxx12) | Android (Chrome, Web NFC) | OpenSpool, OpenPrintTag | OpenSpool, OpenPrintTag | – | [GitHub](https://github.com/paxx12/PrintTag-Web) (source) | [![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/paxx12) |
| [NFC Tools](https://www.wakdev.com/en/apps/nfc-tools.html) | [wakdev](https://github.com/wakdev) | Android ([Google Play](https://play.google.com/store/apps/details?id=com.wakdev.wdnfc)), iOS ([App Store](https://apps.apple.com/us/app/nfc-tools/id1252962749)) | OpenPrintTag, OpenTag3D, OpenSpool, Any NDEF | OpenPrintTag, OpenTag3D, OpenSpool, Any NDEF | – | Closed source | — |
| [TigerTag Studio Manager](https://github.com/TigerTag-Project/TigerTag-Studio-Manager) | TigerSystem | Windows, macOS, Linux (desktop, ACR122U USB NFC reader recommended) | TigerTag | TigerTag | – | [GitHub](https://github.com/TigerTag-Project/TigerTag-Studio-Manager) (MIT) | — |
| [TigerTag Connect](https://tigertag.io/) | TigerSystem | Android ([Google Play](https://play.google.com/store/apps/details?id=com.tigertag.connect)), iOS ([App Store](https://apps.apple.com/us/app/tigertag-rfid-connect/id6745437963)) | TigerTag | TigerTag | – | Closed source | — |
| [SpoolSense iOS App](https://spoolsense.org/) | SpoolSense | iOS ([App Store](https://apps.apple.com/us/app/spoolsense-nfc-filament-tags/id6789256550)) | OpenPrintTag, OpenTag3D, OpenSpool, TigerTag | OpenPrintTag, OpenTag3D, OpenSpool, TigerTag | - | Closed source | - |
| [SpoolFlux](https://spoolflux.dingdongclick.de/) | SpoolFlux | iOS ([App Store](https://spoolflux.dingdongclick.de/)) | OpenPrintTag, OpenTag3D, OpenSpool, TigerTag, Anycubic ACE | OpenPrintTag, OpenTag3D, OpenSpool, TigerTag, Anycubic ACE | - | Closed source | - |
| [FilaSpool](https://apps.apple.com/us/app/filaspool/id6762657898) | [jacfx7](https://github.com/jacfx7) | iOS ([App Store](https://apps.apple.com/us/app/filaspool/id6762657898)), Android ([Google Play](https://play.google.com/store/apps/details?id=com.jjclar4.filaspool)) | OpenSpool, OpenPrintTag, OpenTag3D | OpenSpool (including `spool_id` and `subtype`) | – | Closed source | — |

**Notes:**

- Custom tags are only readable by the U1 on extended firmware.
- PrintTag-Web requires Chrome on Android (Web NFC API); it cannot read or
  write tags on iOS, desktop Chrome, or other browsers.
- Use **NFC Tools** to inspect an existing tag's type and NDEF records.
- Apps that also link tags to Spoolman spools are listed in
  [Spoolman Integration](../spoolman.md#apps).

## Enabling OpenRFID

The OpenRFID detection system is an alternative to Snapmaker's built-in
filament tag detection, based on the [OpenRFID](https://github.com/suchmememanyskill/OpenRFID)
project. It adds support for tagged spools from multiple manufacturers.

To enable it, navigate to the [firmware-config](../firmware_config.md) web
interface, go to **Snapmaker Components > Filament Detection**, and select
**OpenRFID** or **OpenRFID (force generic vendor)**.

- **OpenRFID** - Filament is identified by brand and type. Spools unrecognized by Snapmaker Orca are hidden in Snapmaker Orca.
- **OpenRFID (force generic vendor)** - Same as OpenRFID, but spools are labeled as Generic so they always appear in Snapmaker Orca.
- **External** - Disables the built-in readers entirely, useful for [external readers](#readers).

| System | Enabled by default | Remarks |
|--------|-------------------|---------|
| Bambu | No | Requires additional configuration (see below) |
| Creality | No | Requires additional configuration (see below) |
| Anycubic | Yes | - |
| Snapmaker | Yes | - |
| Elegoo | No | Elegoo spools tagged with RFID work unreliably |
| [OpenSpool](https://openspool.io/) | Yes | - |
| [OpenTag3D](https://opentag3d.info/) | Yes | - |
| TigerTag | Yes | Fully offline implementation |
| Qidi | Yes | - |
| [SpoolEase](https://spoolease.io/) | No | NTAG NDEF tags; enable the processor to use |

**Bambu / Creality Spool Configuration**

Bambu and Creality tagged spools require authentication keys. Add them to the
OpenRFID user configuration file:

```
/oem/printer_data/config/extended/openrfid_user.cfg
```

For **Bambu** spools:
```ini
[bambu_lab_tag_processor]
key = <your 32 hex character key>
```

For **Creality** spools:
```ini
[creality_tag_processor]
key = <your 32 hex character key>
encryption_key = <your 32 hex character key>
```

After editing, restart the printer.

**Enabling Disabled By Default Tag Systems**

Some tag formats are disabled by default, for example as they do not read
reliably. Enable them in `/oem/printer_data/config/extended/openrfid_user.cfg`
by removing the `#` prefix from the tag processor:

```
# [elegoo_tag_processor]
```

[SpoolEase](https://spoolease.io/) tags (NTAG NDEF) are also supported but not
enabled by default. Add the processor to the same file to use them:

```ini
[spoolease_tag_processor]
```

## RFID Holder Mapping

Under **Filament Detection**, the four tiles show the physical spool holders as
viewed from the front (touchscreen side) and their assigned toolheads. Select
two holders to preview the new assignments,
then choose **Apply swap**. Each toolhead is assigned to exactly one holder.
The controls stay disabled until the page reads the map again. If the log
says the setting was saved but a service failed to restart, refresh the page
and restart the printer before printing. Repeating the swap would undo it.

The map is stored in `extended2.cfg` and is independent of the selected
detection provider and multiACE mode.

- **Snapmaker:** a request for a toolhead reads its mapped physical holder, and
  the result is stored under that toolhead.
- **OpenRFID:** generated reader-slot settings route the selected physical
  antenna to the mapped toolhead. They load after `openrfid_user.cfg`, so the
  Firmware Config mapping takes precedence over custom `slot_0_reader` through
  `slot_3_reader` sections there. Other OpenRFID options, such as tag-processor
  keys, are unaffected.
- **External:** the **External Reader Channels** option is shown only when
  External detection is selected. External readers normally send the
  destination toolhead in the API `channel` field, so the default preserves
  that behavior. Select **Physical holder (apply mapping)** only if the external
  reader sends the holder index.

Changing a mapping saves it and restarts Klipper; OpenRFID also restarts when it
is active. Apply changes only while no print is running.

## RFID Reader Power

Which setting to use: see the [guidance](../firmware_config.md#rfid-reader-power-slots-3-and-4).

Slots 3 and 4 share one reader chip (as do slots 1 and 2). Only the coil select
differs, so with slot 3 selected the coil of slot 4 can still wake slot 4's tag,
which then collides with the right tag or answers instead. In
[#792](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/issues/792)
slot 3 was affected by a tagged spool on slot 4, with NTAG, Mifare Classic
(Bambu Lab) and Snapmaker tags. The reverse was not seen with the tag on the hub
side of the spool, but with a Snapmaker spool on slot 3, lowering only slot 3
made slot 4 stop reading, so both slots are lowered together. Only slots 3 and 4
were reported.

`reduced` sets the stock `rf_power` option of slots 3 and 4 to `low` (about a
quarter of full drive: CWGsP 0x10, CWGsN 0x4, the values reported working on
hardware); `stock` changes nothing. It applies to Snapmaker and OpenRFID
detection and is stored in `extended2.cfg`:

```ini
[rfid_power]
slot34: reduced
```

Unset or invalid values mean `stock` (a warning is logged). Each time Klipper
starts, `extended/klipper/rfid_slot34_reduced.cfg` is linked to the stored reduced-power
config (Snapmaker detection only) or removed. When power is reduced, OpenRFID
applies the power settings to the toolheads assigned to physical holders 3
and 4, even after a swap across sides. It loads these settings before
`openrfid_user.cfg` so custom power values still take precedence.

Since firmware 2.2.0, Klipper's `[fm175xx_reader]` has per-channel `rf_power`
options (`max`, `high`, `medium`, `low`). `reduced` sets `soc_ch_2_rf_power`
(slot 3) and `soc_ch_1_rf_power` (slot 4) to `low`. The stock configs set all
channels to `max`, except `printer_v2.cfg`, which sets slot 3 to `medium`. So
on those boards `stock` means `medium` for slot 3 with Snapmaker detection. The
OpenRFID reader does not read these options and uses full drive for `stock`.

Advanced: for Snapmaker detection, a file of your own in `extended/klipper/`
whose name sorts after `rfid_slot34_reduced.cfg` can override single values, e.g.
`soc_ch_2_rf_power: medium` under `[fm175xx_reader]`. For OpenRFID, set
`cw_gsp` / `cw_gsn` on `[gpio_enabled_rfid_reader slot_N_reader]` in
`openrfid_user.cfg`.

## Manual Commands

- Read tag: `FILAMENT_DT_UPDATE CHANNEL=<n>`
- Clear tag data: `FILAMENT_DT_CLEAR CHANNEL=<n>`
- Check current tag: `FILAMENT_DT_QUERY CHANNEL=<n>`

## Troubleshooting

**Tag not detected:**
- Ensure tag is NTAG213/215/216 or Mifare Classic 1K — ISO15693 tags
  (OpenPrintTag) are not supported by the U1 hardware
- Position tag within 1-3cm of reader antenna
- Ensure you place on tag on the side next to the U1 housing, which will depend on which side of the printer you load the spool
- If a vendor tag is present, for example Bambu Lab filament tags, this will usually interfere with reading a user-provided tag (you can cover up the vendor tag with foil tape)
- Manually read tag: `FILAMENT_DT_UPDATE CHANNEL=<n>` then `FILAMENT_DT_QUERY CHANNEL=<n>`
- For OpenRFID issues, open Fluidd **Logs** and fetch `openrfid.log`

**NTAG tags not read:**
- NTAG215/216 support requires extended firmware; original firmware only
  supports Mifare Classic 1K with the Snapmaker proprietary format
