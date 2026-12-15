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

## Adding a language

Translations are welcome as pull requests. How the feature works and how to add
or update a language is in the
[overlay README](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/blob/develop/overlays/firmware-extended/43-feature-gui-i18n/README.md).

## Credits

The mechanism and the Polish translation are by xtronets
([#919](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/919)).
The Italian and Portuguese translations are by u1lab
([#931](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/pull/931)).
