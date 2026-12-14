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

Or set it by hand over [SSH](ssh_access.md), in `extended/extended2.cfg`, and
reboot:

```ini
[components]
gui_language: pl-PL
```

## Limits

- While a language is selected, the language chosen on the touchscreen has no
  effect: the selected language is shown for every stock language except those
  listed next.
- Hebrew, Korean, Japanese and Chinese are not replaced. The GUI draws them
  with their own fonts, which the translations were not made for. Selecting one
  of them on the touchscreen shows the stock texts.
- Only the stock Snapmaker UI is translated, not
  [HelixScreen](helixscreen.md), the web interfaces or other apps. Nothing is
  changed while HelixScreen is the selected GUI.
- The translations need characters that the GUI font Roboto has: Latin and
  Cyrillic scripts. Languages that need other fonts, such as Arabic, Greek or
  Thai, are not possible this way.

## How it works

The stock UI (`/usr/bin/gui`) reads its texts from JSON files in
`/home/lava/resource`: `locales/<code>.json` for the UI and
`text/exception_<code>.json` for error messages. The `gui` binary is not
changed. The firmware ships the translations in the same layout under
`/usr/local/share/gui-i18n`. When a language is selected, the
`/etc/hooks/lmd.d/35-gui-i18n.sh` hook bind-mounts its two files read-only over
every stock language file before `lmd` starts the UI. The mounts live only in
memory: selecting `stock` removes them at the next `lmd` start and there is
nothing to undo on disk.

## What the build checks

The build fails when a bundled translation does not fit the stock firmware it
is built on. For each language, the check compares both files with the stock
English files and reports:

- a stock key that is missing, or a key that stock no longer has;
- a different structure or value type, or a different `_meta` version;
- different placeholders (`%s`, `%d`, `{name}`, `#`, and the `_` between the
  title and text of an error message);
- an empty string where English has text;
- a character that the Roboto font of the GUI does not have.

It also fails when a stock language that needs its own font is not in the
hook's skip list, or the settings options differ from the bundled languages.
After a stock firmware update, the build therefore stops until the
translations are brought up to date.

## Adding or updating a language

Files are in `overlays/firmware-extended/43-feature-gui-i18n/`.

1. Add `root/usr/local/share/gui-i18n/locales/<code>.json` and
   `text/exception_<code>.json`. Start from the stock `en-GB` files in
   `tmp/extracted-<version>/rootfs/home/lava/resource/` (see
   [Extract Firmware](development.md#extract-firmware)) and keep their keys.
2. Add an option for `<code>` in
   `26_settings_snapmaker_components_gui_language.yaml` and the code to the
   comment in `extended2.cfg`.
3. Add a row to the table above.
4. Run the build. It prints one `OK` line per language, or the list of
   problems.

For a new stock firmware, translate the keys that the build reports as missing
and update those whose English text changed.

## Credits

The mechanism and the Polish translation are by xtronets
([#919](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/919)).
The Italian and Portuguese translations are by u1lab
([#931](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/931)).
