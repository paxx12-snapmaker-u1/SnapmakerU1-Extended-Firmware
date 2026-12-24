# Touchscreen translations

Extra languages for the stock touchscreen UI. User documentation is in
[`docs/touchscreen_translations.md`](../../../docs/touchscreen_translations.md).

## How it works

The stock UI (`/usr/bin/gui`) reads its texts from JSON files in
`/home/lava/resource`: `locales/<code>.json` for the UI and
`text/exception_<code>.json` for error messages. The `gui` binary is not
changed. The overlay ships the translations in the same layout under
`/usr/local/share/gui-i18n`.

When a language is selected, the `/etc/hooks/lmd.d/35-gui-i18n.sh` hook
bind-mounts its two files read-only over `locales/en-GB.json` and
`text/exception_en-GB.json` before `lmd` starts the UI. The mounts live only in
memory: selecting `stock` removes them at the next `lmd` start and there is
nothing to undo on disk. pushraker reads `exception_en-GB.json` too, so its
error notifications use the selected language.

## What the build does

`scripts/01-gui-i18n.sh` runs `scripts/compare_keys.py` on all
`gui-i18n/locales/*.json` files against the stock `locales/en-GB.json`, and on
the matching `text/exception_<code>.json` files against the stock
`text/exception_en-GB.json`, of the firmware it is built on. It prints `OK` per
file, or fails the build and lists what differs:

- a stock key that is missing, or a key that stock does not have, at any level
- a value of another type
- a text with a different number of `#` or `%` characters than stock. The GUI
  replaces `#` with a number

After a stock firmware update that adds keys, the build therefore stops until
the translations are brought up to date.

The build then writes the **Touchscreen Language** setting: the static part
from `scripts/26_settings_snapmaker_components_gui_language.yaml.tpl`, then one
option per language, labelled with its `language_name`. It fails if a file is
not named like `pl-PL.json`.

## Adding or updating a language

1. Add `root/usr/local/share/gui-i18n/locales/<code>.json` and
   `root/usr/local/share/gui-i18n/text/exception_<code>.json`. Start from the
   stock `en-GB` files in `tmp/extracted-<version>/rootfs/home/lava/resource/`
   (see [Extract Firmware](../../../docs/development.md#extract-firmware)),
   keep their keys and set `language_name` to the name of the language in that
   language.
2. Add a row to the language table in `docs/touchscreen_translations.md`, and
   the code to the `gui_language` comment in `extended2.cfg` and to
   `docs/firmware_config.md`.
3. Run the build. It prints `OK` for each file, or what to fix.

The GUI draws English with the Roboto font, which has Latin and Cyrillic
characters only.

For a new stock firmware, translate the keys that the build reports as missing
and update those whose English text changed.
