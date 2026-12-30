---
title: Spoolman Integration
---

# Spoolman Integration

Automatic filament metadata sync and spool tracking via
[Spoolman](https://github.com/Donkie/Spoolman).

> Setting this up for the first time? See the
> [NFC Tags & Spoolman Setup Guide](nfc_spoolman_setup.md).

## What It Provides

- Resolves a Spoolman spool by ID or RFID card UID and applies its
  metadata (vendor, material, variant, colour) to the extruder channel.
- Associates RFID card UIDs with spools automatically, so scanning a
  known card loads its filament without any manual step.
- Tracks the active spool in Moonraker so Spoolman can update remaining
  filament weight as you print.

## Screenshots

**Filament Manager** (`/filament/`) reconciles each channel across Official
tag data, User-set filament, the active Spoolman spool, and the raw RFID
tag:

![Filament Manager](screenshots/filament-manager.png)

## Enabling

Enable in the [firmware-config](firmware_config.md) web interface under
**Settings > Integrations > Spoolman Integration**, and enter the Spoolman
URL including scheme and port (e.g. `http://192.168.1.100:7912`). Set the same
toggle to **Disabled** to turn it off.

## Creating a Spool

The **Create** tab of the **Spoolman** dialog makes a new spool for the
detected tag and assigns it. It is enabled on any channel with no spool
assigned whose tag reports a UID — on a channel that already has one, assign a
spool instead. The form is seeded from the tag's vendor, material, colour and
other data when it carries them; a blank or third-party tag starts from the
palette defaults and is filled in by hand, then linked to the new spool by its
UID. The filament name and density follow the chosen material, subtype and
colour until edited. The form uses the same palettes as **User**, with
diameter, density, and temperatures under **Advanced**.

![Create tab, seeded from the detected tag](screenshots/filament-manager-spoolman-create-spool.png)

UID ownership is rechecked on submit: if the tag turns out to belong to a spool
already, that spool is assigned instead of a duplicate being created.
With [native tags](#card-uid-storage) the tag is linked to the new spool right
after it is created; otherwise it is stored in `card_uids`.

## Assigning a Spool

The **Assign** tab, which the card's **Spoolman** button opens on, lists each
spool's stored card UIDs. The spool already assigned to that extruder comes
first, then those carrying the same filament as the detected tag — same
vendor, material, variant, colour — under **Suggested spools**. Use it to store
a spool's second tag, or to link a blank tag to a spool that already exists.
Hovering the card's Spoolman badge lists the spool's stored UIDs.

![Assign tab, with the suggested spool listed first](screenshots/filament-manager-spoolman-suggested-spools.png)

## Card UID Storage

SpoolLink records which RFID card belongs to which spool in one of two
stores, picked under **Spoolman Tag Storage** in firmware-config. The setting
is shown once Spoolman Integration is enabled. Native tags are experimental.

- **Card UIDs** (default) - the `card_uids` spool extra field. Works with every
  Spoolman version and every app listed [below](#apps).
- **Spoolman native tags** - Spoolman's NFC/RFID tags, shown in the spool's
  **Tags** section. Needs Spoolman v0.27.0 or newer, and an app that
  supports native tags; the [not supported apps](#not-supported-apps) stop
  finding spools.

Switching moves every existing link to the new store and clears it from the
old one, with Moonraker stopped meanwhile. A card listed on more than one
spool, or one that could not be moved, is left where it was and reported;
fix it in Spoolman, then run **Retry Spoolman Tag Migration** under
Troubleshooting in firmware-config. Moving to native tags drops a
`card_uids` entry for a card already tagged on another spool, as that tag is
the newer link. Filament Manager uses the same store.

The setting is stored as `tag_store` (`card_uids` or `native`) in the
`[spoolman]` section of `extended2.cfg`. Editing it by hand switches the store
without moving any links.

## Card Cache

SpoolLink keeps the last resolved spool of every scanned card in
`/oem/printer_data/config/extended/spoollink/<UID>.json`. The cache is only used
when Spoolman cannot be reached while a card is scanned.

Entries expire so that cards which are no longer used do not stay forever. An
entry is removed when it was not written for 14 days.

**The age is measured on Spoolman's clock, not the printer's.** The printer clock
may be wrong or unsynchronized (NTP unreachable, no battery-backed clock), which
would drop entries too early or keep them forever. Every Spoolman response
carries its time in the `Date` header, and SpoolLink uses that instead:

- every successful scan overwrites the entry of that card and sets its file
  modification time (`mtime`) to Spoolman's time from that response. Writing the
  entry does not depend on this; if setting the time fails, the entry is still written
- the first Spoolman response of a new day (Spoolman's calendar, UTC) starts an
  expiry run, which removes the entries older than 14 days. When Klippy becomes
  ready, SpoolLink asks Spoolman for its time (`GET /api/v1/info`) so that the
  first run does not have to wait for a scan. After that, the first scan that
  reaches Spoolman after midnight starts the next run, so a printer that stays up
  for days is cleaned up as well
- a run does not wait for Spoolman or for a scan, and it cannot interleave with
  the writing of a cache entry. Nothing is removed while Spoolman cannot be reached. If
  Spoolman is not up when Klippy becomes ready, the first run starts with the
  first scan that reaches it
- the first run after an update only sets the `mtime` of the existing entries to
  Spoolman's time, so their 14 days start then. The marker file `.spoolman-time`
  in the cache directory records that this happened. An entry whose `mtime`
  cannot be set is skipped with a warning and does not stop the others
- without a usable `Date` header in the responses (for example, behind a proxy
  that removes it), no entry expires and the cache stays as it is

A card that was not scanned for 14 days is no longer in the cache. If Spoolman
is unreachable when it is scanned the next time, it cannot be resolved offline.

## Apps

Community apps that support SpoolLink, so scanning a tag resolves its spool
automatically when the filament is loaded. Apps without Spoolman native tags
are listed separately as [not supported](#not-supported-apps).

| App | Author | Platform | Reads | SpoolLink support | Legacy Spools | Spoolman tags | Source | Support the author |
|-----|--------|----------|-------|--------------------|----------------|---------------|--------|---------------------|
| [SpoolLink (Android)](https://github.com/paxx12-snapmaker-u1/spool-link-apps) | [paxx12](https://github.com/paxx12) | Android ([releases](https://github.com/paxx12-snapmaker-u1/spool-link-apps/releases/latest); or build from source) | OpenSpool; any tag by UID (NTAG, Mifare Classic) | Reference implementation — links tags to spools by UID, pre-fills from OpenSpool tags | ✅ (see notes) | ✅ (see notes) | [GitHub](https://github.com/paxx12-snapmaker-u1/spool-link-apps) (GPL-3.0) | — |
| [SpoolLink (iOS)](https://github.com/paxx12-snapmaker-u1/spool-link-apps) | [paxx12](https://github.com/paxx12) | iOS ([releases](https://github.com/paxx12-snapmaker-u1/spool-link-apps/releases/latest) IPA — sideload via AltStore or similar; building from source requires a paid Apple Developer account for the NFC entitlement) | OpenSpool; any tag by UID (NTAG only — no Mifare Classic on iOS) | Reference implementation — links tags to spools by UID, pre-fills from OpenSpool tags | ✅ (see notes) | ✅ (see notes) | [GitHub](https://github.com/paxx12-snapmaker-u1/spool-link-apps) (GPL-3.0) | — |
| [SpoolPainter](https://github.com/ni4223/SpoolPainter) | [ni4223](https://github.com/ni4223) | Android ([Google Play](https://play.google.com/store/apps/details?id=com.spoolpainter.app)) | OpenSpool; Bambu Lab, Snapmaker, QIDI, Anycubic, Elegoo, Creality (vendor decode + prefill; Bambu Lab and Creality need a per-brand key); any tag by UID for pairing | Links tags to spools; create-and-pair spools, multi-tag binding, vendor tag pairing | ✅ (see notes) | ✅ (see notes) | [GitHub](https://github.com/ni4223/SpoolPainter) (GPL-3.0) | [![Polymaker](https://img.shields.io/badge/Polymaker-108474?logo=shopify&logoColor=white)](https://shop.polymaker.com/NI42)<br>[![US](https://img.shields.io/badge/Snapmaker%20US-00B2E3?logo=shopify&logoColor=white)](https://snapmaker-us.myshopify.com?ref=ni42) [![EU](https://img.shields.io/badge/Snapmaker%20EU-00B2E3?logo=shopify&logoColor=white)](https://snapmaker-eu.myshopify.com?ref=ni42) [![Global](https://img.shields.io/badge/Snapmaker%20Global-00B2E3?logo=shopify&logoColor=white)](https://test-snapmaker.myshopify.com?ref=ni42)<br>Snapmaker Referral Code: `ni42` |
| [SpoolKid](https://github.com/marko-p/SpoolKid) | [Marco](https://github.com/marko-p) | iOS ([TestFlight beta](https://testflight.apple.com/join/Y4BmejQk); or build from source) | OpenSpool, OpenTag3D, ELEGOO, Anycubic ACE; any other tag by UID (including Mifare Classic) | Links tag UIDs to spools, including UID-only linking for Mifare Classic and other tags it can't otherwise read | – | ✅ (see notes) | [GitHub](https://github.com/marko-p/SpoolKid) (AGPL-3.0, see notes) | [![Ko-fi](https://img.shields.io/badge/Ko--fi-FF5E5B?logo=kofi&logoColor=white)](https://ko-fi.com/spoolkid) |
| [Spool Studio](https://github.com/GeorgHo/SpoolStudio) | [GeorgHo](https://github.com/GeorgHo) | Android ([releases](https://github.com/GeorgHo/SpoolStudio/releases/latest)) | OpenSpool; Bambu Lab (with user-provided key); legacy Spool Studio tags (for conversion); any tag by UID | Links tags to spools via NFC card UID; writes Paxx12-compatible OpenSpool tags and shows the printer-reported toolhead status | ✅ (see notes) | ✅ (see notes) | [GitHub](https://github.com/GeorgHo/SpoolStudio) (MIT) | [![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/georgho) |
| [FilaSpool](https://apps.apple.com/us/app/filaspool/id6762657898) | [jacfx7](https://github.com/jacfx7) | iOS ([App Store](https://apps.apple.com/us/app/filaspool/id6762657898)), Android ([Google Play](https://play.google.com/store/apps/details?id=com.jjclar4.filaspool)) | OpenSpool, OpenPrintTag, OpenTag3D | Links tags to spools by UID on write and on read, in `card_uids` and, on Spoolman 0.27.0+, as native Spoolman tags; writes Paxx12-compatible OpenSpool tags; multiple tags per spool; reusing a tag for another spool moves its UID | ✅ (see notes) | ✅ per its author (see notes) | Closed source | — |

### Not Supported Apps

These apps have no support for Spoolman native tags and store links only in
`card_uids`. They work only while [Card UID Storage](#card-uid-storage) is set
to **Card UIDs** (the default), and stop finding spools once it is switched to
**Spoolman native tags**.

| App | Author | Platform | Reads | SpoolLink support | Legacy Spools | Spoolman tags | Source | Support the author |
|-----|--------|----------|-------|--------------------|----------------|---------------|--------|---------------------|
| [SpoolTagger](https://codeberg.org/NiftyBits/SpoolTagger) | [NiftyBits](https://codeberg.org/NiftyBits) | Windows, Linux (desktop, ACR122U USB NFC reader; [releases](https://codeberg.org/NiftyBits/SpoolTagger/releases/latest)) | OpenSpool (NTAG); Mifare Classic by UID only | Links tags to spools (up to 2 tags per spool) | ✅ (see notes) | **Not supported** — `card_uids` only | [Codeberg](https://codeberg.org/NiftyBits/SpoolTagger) (MIT) | [![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/NiftyBits) |
| [3DMRP](https://github.com/MKloberg/3dmrp) | [MKloberg](https://github.com/MKloberg) | Self-hosted (Windows; [releases](https://github.com/MKloberg/3dmrp/releases/latest)), phone via Chrome on Android | Any tag by UID (Web NFC scan-to-select; no content parsing) | Print-farm manager — links tags to spools, NFC scan-to-select; also AFC lane control and U1 touchscreen mirror | – (see notes) | **Not supported** — `card_uids` only | [GitHub](https://github.com/MKloberg/3dmrp) (source, no license) | [![Buy Me A Coffee](https://img.shields.io/badge/Buy%20Me%20A%20Coffee-FFDD00?logo=buymeacoffee&logoColor=black)](https://buymeacoffee.com/mkloberg) |

### App Notes

- **Legacy Spools** means the app converts an older tag into a SpoolLink
  link, so spools tagged before SpoolLink keep resolving:
  - **SpoolLink apps** (Android and iOS) — a scanned tag carrying an
    OpenSpool `spool_id` is linked to that spool automatically.
  - **SpoolPainter** — a scanned tag carrying an OpenSpool `spool_id`
    resolves its spool and offers to re-pair it.
  - **SpoolTagger** — migrates the whole Spoolman library in one pass on
    startup.
  - **FilaSpool** — reads OpenSpool, OpenPrintTag and OpenTag3D tags; a
    scanned tag carrying a `spool_id` that belongs to one of its
    Spoolman-linked spools has its UID registered on that spool, so tags
    written earlier don't need rewriting. Tags without a `spool_id`
    (including OpenTag3D) are read for their filament data but not linked.
  - **3DMRP** — writes the current convention since v0.8.1; earlier links
    are updated on the next rescan.
  - **Spool Studio** — v3 converts tags written by its own older
    (pre-SpoolLink) spool-id format after confirmation; v2 stable remains
    available for older firmware that predates SpoolLink.
- **Spoolman tags** means the app reads and writes Spoolman's native NFC/RFID
  tags (Spoolman v0.27.0 or newer), so it keeps working when
  [Card UID Storage](#card-uid-storage) is set to **Spoolman native tags**.
  Except where noted, set the app to the same store as the printer: the
  printer reads only one.
  - **SpoolLink apps** (Android and iOS) — from v0.2.0, **Settings → Tag
    Storage** picks **Card UIDs** (the default) or **Spoolman native tags**;
    only the selected store is read and written.
  - **SpoolPainter** — from v2.5.0, **Settings → Spoolman tag storage** picks
    **Card UIDs** (the default) or **Spoolman native tags**; only the selected
    store is read and written. Switching copies the links to the new store and
    keeps the old ones.
  - **SpoolKid** — from v0.24, with separate switches for the two stores; a
    native tag wins on read, and Settings can copy links between them. From
    v0.37 it turns on the store the printer reads and copies the links into it.
  - **Spool Studio** — from v3.1.0. From v3.1.3, a per-server setting picks
    both stores (the default, where a native tag wins on read), only
    `card_uids`, or only native tags. Settings can also copy `card_uids` links
    into native tags.
  - **FilaSpool** — on Spoolman v0.27.0 or newer, writes both stores, so it
    works with either printer setting. This is its author's
    statement; the app is closed source, so it could not be checked.
- **Source**: except for FilaSpool, the latest release of every app has
  public source.
  - **SpoolKid** — open source under MIT up to v0.9, then developed privately.
    Source is public again since v0.34 (November 2026), now under AGPL-3.0.
  - **3DMRP** — the repository is public but has no license file.
- 3DMRP's Android support is its Chrome-based mobile NFC client (Web NFC
  API); the print-farm server itself runs on Windows only.
- Apps that write filament data (material, colour, temperatures) to tags
  are listed in [RFID Format & Reader Design](design/rfid.md#apps).

## External Readers

Community hardware readers push detected tags to the same
`filament_detect/set` webhook the printer's built-in readers use. For a tag
to resolve a Spoolman spool by UID, the reader must report the UID for every
detected tag — even one it can't otherwise read — the same way
[OpenRFID](design/rfid.md#enabling-openrfid) falls back to a UID-only report
when a tag can't be parsed:

| Project | Author | SpoolLink support | Source | Support the author |
|---------|--------|--------------------|--------|---------------------|
| External - wasikuss: [snapmaker-u1-remote-rfid-reader](https://github.com/wasikuss/snapmaker-u1-remote-rfid-reader) | [wasikuss](https://github.com/wasikuss) | Partial — only reports a tag when its payload validates as OpenSpool JSON; unreadable, blank, or vendor-format tags are never reported, so those spools can't be resolved by UID | [GitHub](https://github.com/wasikuss/snapmaker-u1-remote-rfid-reader) (MIT) | — |
| External - baze: [snapmaker-u1-drybox-nfc-reader](https://gitlab.com/baze/snapmaker-u1-drybox-nfc-reader) | [baze](https://gitlab.com/baze) | Full — reports the UID for every detected tag by default ("UID-only" mode); can optionally switch to a full-read mode that also sends OpenSpool metadata, but then skips tags that aren't valid OpenSpool | [GitLab](https://gitlab.com/baze/snapmaker-u1-drybox-nfc-reader) (CC BY-NC 4.0) | — |

Hardware and setup details for both readers are in
[RFID Format & Reader Design](design/rfid.md#readers).

## GCode Commands

### `SET_SPOOL_ID`

Assign a Spoolman spool to an extruder channel. Reads the channel's RFID
card UID, binds it to the spool (so a later scan resolves automatically),
and applies the filament metadata to the channel:

```
SET_SPOOL_ID LANE=E0 SPOOL_ID=5
```

| Parameter | Default | Description |
|-----------|---------|-------------|
| `LANE` | — | Lane name (e.g. `E0`); resolved through [AFC-Lite](afc-lite.md) when enabled, otherwise from the name itself |
| `CHANNEL` | — | Extruder channel index (`0`-`3`), used instead of `LANE` |
| `SPOOL_ID` | `0` | Spoolman spool ID; `0` clears the assignment and unlinks the channel's card from Spoolman, so the next scan does not reassign it |

The macro is provided by the Spoolman integration itself, so it is
available whenever Spoolman is enabled, with or without AFC-Lite.

## Known Conflicts

- **Leftover pre-SpoolLink Spoolman macros.** If Spoolman was previously
  wired up by hand (e.g. a community `spoolman_multi_tool`-style Klipper
  include with `CHANGE_SPOOL` and related macros) before switching to
  SpoolLink, that file conflicts with the integration and can leave
  Klipper failing to start with an error such as:

  ```
  [Errno 2] No such file or directory: '/printer_data/config/variables.cfg'
  ```

  Rename or remove the old include (e.g. add a `.bak` suffix) before
  enabling Spoolman here. See
  [#567](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/567#issuecomment-5118303479)
  for a reported case and workaround.

## Limitations

- Spoolman must be reachable from the printer over HTTP.
- Creation and RFID assignment require Spoolman's current v1 API.
- UID ownership checks use the same 1000-spool candidate limit as SpoolLink.
- Variant defaults to `Basic` for Snapmaker-branded filaments when not
  set in Spoolman; empty for all other vendors.

For the wire format, custom fields, and component flow see the
[design notes](design/spoolman.md). For AFC lane status that surfaces
`spool_id` see [AFC-Lite](afc-lite.md).
