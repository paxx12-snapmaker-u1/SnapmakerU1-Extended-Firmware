---
title: Touchscreen Translations
---

# Touchscreen Translations

Shows the stock Snapmaker touchscreen UI, all menus and error messages, in an
extra language. Off by default.

| Option | Language |
|---|---|
| `stock` | Languages of the stock firmware (default) |
| `pl-PL` | Polski (Polish) |
| `it-IT` | Italiano (Italian) |
| `pt-PT` | Português (Portuguese, Portugal) |

## Selecting a language

1. Open the [firmware-config](firmware_config.md) web interface.
2. Under Snapmaker Components, pick the language in **Touchscreen Language**.
   The touchscreen UI restarts.
3. On the touchscreen, select English. It now shows the selected language.

Or set it by hand over [SSH](ssh_access.md), in `extended/extended2.cfg`, and
reboot:

```ini
[components]
gui_language: pl-PL
```

## Limits

- The selected language replaces English only. The other stock languages are
  unchanged, so select English on the touchscreen to see it.
- Only the stock Snapmaker UI is translated, not
  [HelixScreen](helixscreen.md), the web interfaces or other apps. Nothing is
  changed while HelixScreen is the selected GUI.
- [Push notifications](notifications.md) take error messages from the same
  English file, so they are sent in the selected language as well.
- The GUI draws English with the Roboto font, which has Latin and Cyrillic
  characters. Languages that need other fonts, such as Arabic, Greek or Thai,
  are not possible this way.

## How it works

The stock UI (`/usr/bin/gui`) reads its texts from JSON files in
`/home/lava/resource`: `locales/<code>.json` for the UI and
`text/exception_<code>.json` for error messages. The `gui` binary is not
changed. The firmware ships the translations in the same layout under
`/usr/local/share/gui-i18n`. When a language is selected, the
`/etc/hooks/lmd.d/35-gui-i18n.sh` hook bind-mounts its two files read-only over
`locales/en-GB.json` and `text/exception_en-GB.json` before `lmd` starts the UI.
The mounts live only in memory: selecting `stock` removes them at the next
`lmd` start and there is nothing to undo on disk.

## What the build does

For each language in `gui-i18n/locales/`, `scripts/01-gui-i18n.sh` runs
`scripts/compare_keys.py` on both files against the stock `en-GB` files of the
firmware it is built on. The build fails and lists the keys when a translation
misses a stock key, has one that stock does not have, has a value of another
type, or a text whose markers differ from stock: `%s`, `%d` and the like, and
`#`, which the GUI replaces with a number. After a stock firmware
update that adds keys, the build therefore stops until the translations are
brought up to date.

The build then writes the **Touchscreen Language** setting with one option per
language, labelled with its `language_name`.

## Adding or updating a language

Files are in `overlays/firmware-extended/43-feature-gui-i18n/`.

1. Add `root/usr/local/share/gui-i18n/locales/<code>.json` and
   `text/exception_<code>.json`. Start from the stock `en-GB` files in
   `tmp/extracted-<version>/rootfs/home/lava/resource/` (see
   [Extract Firmware](development.md#extract-firmware)), keep their keys and
   set `language_name` to the name of the language in that language.
2. Add a row to the table above.
3. Run the build. It prints one `OK` line per language, or the keys to fix.

For a new stock firmware, translate the keys that the build reports as missing
and update those whose English text changed.

## Credits

The mechanism and the Polish translation are by xtronets
([#919](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/919)).
The Italian and Portuguese translations are by u1lab
([#931](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/931)).
