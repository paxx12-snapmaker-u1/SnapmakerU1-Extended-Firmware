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
config (Snapmaker detection only) or removed; OpenRFID is given its stored
config at start only when `reduced`.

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
- Identify or write a tag: see [Writing tags](#writing-tags)

## Writing tags

With Snapmaker detection, the printer writes OpenSpool tags to NTAG215 and
NTAG216 through its own reader. It is not available with OpenRFID or External
detection, where the Klipper reader is disabled; the commands then answer
`built-in RFID reader is disabled`. `CHANNEL` is `0` to `3`, the same channel
as `FILAMENT_DT_UPDATE`.

```text
FILAMENT_TAG_PEEK CHANNEL=0
FILAMENT_TAG_WRITE CHANNEL=0 UID=04A1B2C3D4E5F6 TYPE=PLA COLOR=FF0000 BRAND=Generic SUBTYPE=Basic MIN_TEMP=190 MAX_TEMP=220 BED_MIN_TEMP=50 BED_MAX_TEMP=60
; wait for "channel 0: tag 04A1B2C3D4E5F6 written" in the console
FILAMENT_TAG_PEEK CHANNEL=0
FILAMENT_DT_UPDATE CHANNEL=0
```

- `FILAMENT_TAG_PEEK CHANNEL=<n>` reports the tag's `UID`, its type, its
  content (`empty`, `OpenSpool <brand> <type> <subtype> #<colour>`, or
  `other data`) and whether it can be written. The reader stops it after 60 s.
  With no tag on the channel it answers `channel <n>: no tag`. No tag, a
  failed read and the time limit are reported in the console, not as command
  errors, because a command error raises a machine exception on the U1
  screen. Only a refused command, such as a busy reader or a running print,
  is a command error
- `FILAMENT_TAG_WRITE CHANNEL=<n> UID=<hex> TYPE=<type> COLOR=<RRGGBB>` writes
  one OpenSpool record. Optional: `BRAND` (default `Generic`), `SUBTYPE`,
  `MIN_TEMP`, `MAX_TEMP`, `BED_MIN_TEMP`, `BED_MAX_TEMP`, `ALPHA` (0 to 255),
  `WEIGHT` (g), `DIAMETER` (mm), `ADDITIONAL_COLORS` (up to 4, comma
  separated `RRGGBB`), `OVERWRITE=1`. `UID` and colours take hex digits only,
  colours with an optional `#`, `UID` with optional `:` separators. The command
  returns when the tag checks have passed and the page writes start, with
  `writing tag <UID> (<n> pages)`, or with the refusal. Its one result is
  printed to the console when it ends. If the checks take over 30 s, it
  returns with `checking tag <UID>` and the result follows the same way. The reader stops a write at its next step after 120 s and it fails;
  a write whose last page is already written still ends as written. A peek or
  write stopped by its time limit ends with `state` `failed`
- `FILAMENT_TAG_CANCEL` stops a running write before its next page. A peek
  cannot be cancelled: it holds the G-code queue until it ends

A new command is refused until the reader has finished the previous job, also
after a timeout.

Progress is in the `filament_tag_writer` printer object: `state` (`idle`,
`peek`, `writing`, `done`, `failed`, `cancelled`), `channel`, `uid`,
`progress`, `total` and `message`.

The written tag is not loaded into the filament slot. Run
`FILAMENT_DT_UPDATE CHANNEL=<n>` to read it as a normal tag.

Rules:

- Commands are refused unless `print_stats` reports `standby`, `complete`,
  `cancelled` or `error`. The state, the time limit and `FILAMENT_TAG_CANCEL`
  are checked when the command runs, before every tag selection and every
  read of the inspection, and right before every page write. This is best
  effort, there is no print-start lock: a print that starts during a page
  write is seen before the next one, so one page write, the last page 4 write
  included, can overlap the start of a print
- `UID` must be the one `FILAMENT_TAG_PEEK` reported. Only a wake-up that ends
  on the reader chip's timer without an answer or an error counts as no tag. A
  collision, also one flagged together with the timer, a wake-up that ends on
  the host's own time limit, a timeout after a tag answered the wake-up, or any
  other error ends the job without a retry
- A page write or its read-back is retried after a NAK, no answer or wrong
  data read back. A collision or any other error there ends the job without a
  retry, with the tag as described below
- Channels `0` and `1` share one reader chip, as do `2` and `3`. The other
  channel of the pair must give no answer or another tag's `UID`; the same tag,
  a collision or an error there is refused
- Only NTAG215 and NTAG216 are written: `GET_VERSION` must be
  `0004040201001103` or `0004040201001303`, and the capability container
  `E1 10 3E 00` or `E1 10 6D 00`. NTAG213, other NTAG-like tags, MIFARE Classic,
  tags with lock bits set, password protection that starts inside the
  capability container's data area (below page 128 on NTAG215, below page 222
  on NTAG216), the UID or
  counter mirror on, unreadable configuration pages, or a `UID` starting with
  `E1` are refused
- When a write is retried, the tag is selected again, the other channel is
  checked again, and `GET_VERSION`, pages 0 to 3, the lock and the
  configuration pages must match the first inspection. The data area must
  hold the inspected data with the pages written so far, and the page being
  retried its old or its new data; anything else is another tag
- Only pages 4 to 127 are written, which limits the record to 496 bytes on both
  types. Pages 0 to 3, the lock bytes, the configuration and the password pages
  are never written
- A tag that already holds data is refused without `OVERWRITE=1`. Empty means
  that the TLVs up to the terminator are only NULL TLVs, lock and memory
  control TLVs with a 1-byte length of 3, and empty NDEF message TLVs, and the
  tag does not parse as OpenSpool. The inspection reads the whole data area
  given in the capability container, 496 bytes on NTAG215 and 872 on NTAG216,
  though only pages 4 to 127 are written
- Before the first write, the new record is parsed together with the tag's
  pages 0 to 3 and the data after it. Page 4 is blanked first, then pages 5
  onwards are written, then page 4. For every page write of that plan, every
  mix of the page's old and new bytes is parsed as a normal scan reads the
  tag (pages 0 to 134), and must give the old content, nothing, or the new
  record. Page 4 is blanked with `03 00 FE 00`, else `FE 00 00 00`, else
  `FE FE FE FE`, else left as it is until the end, the first that passes. If
  the new record does not parse or no blank passes, the job stops with the
  tag unchanged
- Every page is read back after it is written, and the whole record is read
  back and parsed at the end. A write that stops part way, also with a page
  half written, leaves a tag that reads as before, as empty, or as the new
  record. `filament_protocol_ndef` reads the capability
  container at page 3 of a full tag image, so `UID` bytes that look like one are
  skipped. It stops at a reserved TLV type, or at a lock or memory control TLV
  whose length is not 3, and refuses an NDEF message that runs past the data
  area given in the capability container. An NDEF message within that area but
  past the data read, over 520 bytes on an NTAG216 in a normal scan, gives its
  complete records
- A WRITE frame waits 25 ms for the tag's answer, over the 10 ms an NTAG
  EEPROM write can take
- Tag access runs on the reader thread between normal reads. It does not
  change the filament slot or `CARD_EVENT_TIME`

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
