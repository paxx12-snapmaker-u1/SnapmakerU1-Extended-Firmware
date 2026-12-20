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

## Uploading a language from the web page

`root/usr/local/share/firmware-config/html/gui-language.js` adds the
**Touchscreen Language Files** card to the firmware-config page. The browser
checks the file names, joins the two files into one bundle and posts it to
`api/upload/gui-language`. `firmware-config.py` handles `/api/upload/<name>` for
every entry under `uploads:` in the functions YAML
(`functions/28_uploads_gui_language.yaml`), and refuses a body larger than
`max_bytes`.

`gui-i18n-import.py --bundle` checks value types and the number of `#` and `%`
against the stock files on the printer and writes the files to
`/oem/printer_data/gui-i18n/{locales,text}`. Unlike `compare_keys.py` it accepts
missing texts, as long as at least half are there. Before `lmd` starts, the hook
fills an uploaded language from the stock English files
(`gui-i18n-merge.py`), so texts added by a firmware update show in English until
the upload is updated. The hook `35-gui-i18n.sh` looks
there when the selected language is not one of the built-in ones, and only uses
it when both files are valid JSON. `gui-restart.sh` stops `lmd`, waits until it
is gone and starts it again.

The card lists the uploaded languages with a **Delete** button each. It posts
the code to `api/upload/gui-language-delete`, and `gui-i18n-delete.py` removes
the two files of that code. Built-in languages cannot be deleted. Deleting the
selected language switches `gui_language` back to `stock` and restarts the
touchscreen UI.

### Arabic

The stock UI draws text from right to left only for Hebrew, and it does not
join Arabic letters. For an `ar-*` code:

- `gui-i18n-import.py` replaces the letters with their joined forms
  (`gui_i18n_arabic.py`, Unicode presentation forms, logical order kept),
- `35-gui-i18n.sh` mounts the files over `locales/he-IL.json` and
  `text/exception_he-IL.json` instead of the English files.

The user selects עברית on the touchscreen to see Arabic. The name in that list
is compiled into the UI. Hebrew is not available while Arabic is selected. The
screen layout is not mirrored. Hindi and Thai, which need other text shaping,
are not supported.

`36-gui-fonts.sh` bind-mounts `Roboto-Medium.ttf` and `Roboto-Bold.ttf` from
`/usr/local/share/gui-i18n/fonts/<code>/` over the stock fonts when that
directory exists for the selected language.
Each font directory has a `NOTICE.md` with the source, the change and the license.
