---
title: Touchscreen Translations
---

# Touchscreen Translations

Adds languages to the stock Snapmaker touchscreen UI: all menus and error
messages.

> **Note**: The stock UI has a fixed, compiled-in list of languages. The
> selected language therefore takes the place of **Turkish**: select
> **Türkçe** on the printer to use it. Turkish is back as soon as the option
> is set to **Stock**. The option is off by default.

## Available languages

| Option | Language |
|---|---|
| `stock` | Stock languages (default) |
| `pl-PL` | Polski (Polish) |

## Using firmware-config Web UI (preferred)

1. Open the [firmware-config](firmware_config.md) web interface.
2. In the Snapmaker Components section, pick the language under
   Touchscreen Language. The printer reboots.
3. On the printer, select **Türkçe** under *Settings → Language*.

Only the stock Snapmaker UI is translated. Nothing changes while
[HelixScreen](helixscreen.md) is the selected touchscreen GUI.

## Manual Setup (advanced)

Requires [SSH access](ssh_access.md) to the printer.

Edit `extended/extended2.cfg`, set `gui_language`:

```ini
[components]
gui_language: pl-PL
```

Then reboot.

## How it works

The stock UI (`/usr/bin/gui`) reads its texts from JSON files in
`/home/lava/resource`:

- `locales/<code>.json` holds the UI texts;
- `text/exception_<code>.json` holds the error messages.

The firmware ships extra languages in the same layout under
`/usr/local/share/gui-i18n`. When a language is selected, the
`/etc/hooks/lmd.d/35-gui-i18n.sh` hook bind-mounts its files over the `tr-TR`
files before `lmd` starts the UI. The bind mounts live only in memory, so
selecting **stock** (or a reboot without the setting) restores the stock UI
with nothing to undo on disk. Texts missing from a translation fall back to
English.

## Adding or updating a language

Translations are kept up to date with new stock firmware using the tools and
the AI skill in
[SnapmakerU1-Firmware-i18n](https://github.com/xtronets/SnapmakerU1-Firmware-i18n).
A new language needs:

1. `locales/<code>.json` and `text/exception_<code>.json` in
   `overlays/firmware-extended/43-feature-gui-i18n/root/usr/local/share/gui-i18n/`;
2. an option for `<code>` in
   `26_settings_snapmaker_components_gui_language.yaml`;
3. a row in the table above.
