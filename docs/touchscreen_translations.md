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
  characters. A language that needs other glyphs needs its own font files, see
  [Uploading your own language](#uploading-your-own-language). Only Arabic and
  Romanian ship with them.

## Uploading your own language

You can add a language without rebuilding the firmware.

1. Prepare two files with the same language code: `<code>.json` for the UI and
   `exception_<code>.json` for the error messages, for example `cs-CZ.json` and
   `exception_cs-CZ.json`. Take the stock `en-GB` files as the template.
2. Open the [firmware-config](firmware_config.md) web interface. At the bottom,
   **Touchscreen Language Files** takes both files from your computer. Press
   **Upload language**.
3. The printer checks both files against the stock files. A file with a wrong
   type or a different number of `#` or `%` characters is refused and nothing is
   saved. Missing texts are shown in English; so are texts that a later firmware
   update adds, until you upload updated files. A good file is stored, the language is selected and the
   touchscreen UI restarts.
4. On the touchscreen, select English. It now shows the uploaded language. For
   an `ar-*` language select עברית (Hebrew) instead, see [Arabic](#arabic).

An uploaded language stays on the printer in `/oem/printer_data/gui-i18n` and
survives a firmware update. Uploading a language does not remove the earlier
ones. **Show Touchscreen Language Status** lists the built-in and uploaded
languages, what is mounted and which fonts are in use.

Roboto has no Arabic glyphs and lacks some Romanian ones (`Ț`, `ț`). For `ar-SA`
and `ro-RO` the firmware ships Roboto files that have them. Any other language
that needs its own glyphs needs fonts added the same way, in
`/usr/local/share/gui-i18n/fonts/<code>/`.

### Arabic

The stock UI draws text from right to left only for Hebrew, and it does not join
Arabic letters. So for an `ar-*` language the printer joins the letters while
saving the files and shows them in place of Hebrew. Select עברית on the
touchscreen to see Arabic; the name in that list cannot be changed. Hebrew is
not available while Arabic is selected. The screen layout is not mirrored, so
buttons stay where they are.

Hindi and Thai need other text shaping and are not supported.

Test translations for Czech, Romanian and Arabic, made with AI and not reviewed
by native speakers, are in
[`examples`](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/tree/develop/overlays/firmware-extended/43-feature-gui-i18n/examples).

## Adding a language

Translations are welcome as pull requests. How the feature works and how to add
or update a language is in the
[overlay README](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/blob/develop/overlays/firmware-extended/43-feature-gui-i18n/README.md).

## Credits

The mechanism and the Polish translation are by xtronets
([#919](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/919)).
The Italian and Portuguese translations are by u1lab
([#931](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/931)).
