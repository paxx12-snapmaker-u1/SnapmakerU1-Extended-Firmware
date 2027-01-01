---
title: Printer Versions
---

# Printer Versions

The U1 comes with two mainboards. `S60klipper` reads the chip model of the main MCU and picks the Klipper config.
`S99firmware-config` reads the same model and creates a flag file, so features can tell the mainboards apart.

| Flag | Main MCU | Klipper config | X, Y and Z drivers |
|---|---|---|---|
| `/var/run/printer-v1` | `stm32f103xe` | `printer.cfg` | TMC2240 (X, Y), TMC2209 (Z) |
| `/var/run/printer-v2` | `gd32h757` | `printer_v2.cfg` | `mclib` |

The chip is the model that `/home/lava/bin/systemUpgrade.sh show-model mcu0` prints. It can differ from the name of the
firmware file: the stock file for `printer-v1` is `at32f403a.bin`, but it reports `stm32f103xe`.

## Other Models

Any other model gets no flag, and a warning with the model is logged. `S60klipper` still starts Klipper with
`printer.cfg` on it. To support a new mainboard, add its model to `detect_printer_version` in `S99firmware-config` and
to the table above.

## When the Flags Exist

- `S99firmware-config` creates one of them each time it starts, before the web interface. Flags are gone after a reboot.
- If the model can't be read, for example because Klipper is stopped and the MCU is off, it retries for about 5 seconds.
  It doesn't retry for a model it doesn't recognise.
- If it can't tell the mainboard, it logs a warning and keeps the flag from an earlier start, if any.
- With no flag, features for a single version stay hidden.
- Klipper starts before the flags exist, so don't use them in `klipper.d` hooks.

## Marking a Feature

Set `if` in the `firmware-config` function to show it only on one version:

```yaml
if: test -e /var/run/printer-v1
```

Use `printer-v2` for features of the `gd32h757` mainboard. Always test for the flag that must exist, not for the
absence of the other one. Combine it with other conditions in a list, or with `any`/`all` (see
[firmware config functions](../development.md#firmware-config-functions)).

`if` only hides the setting. It doesn't remove files that the setting already created.

## Changing the Klipper Config

Patches to `printer.cfg` don't apply to `printer_v2.cfg`. Patch both files, and take the pins from each stock file.
Files in `extended/klipper/` load on both, so they must only use sections that exist in both, unless the setting that
creates them is limited to one version.
