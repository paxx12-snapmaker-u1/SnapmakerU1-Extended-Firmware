---
title: Printer Versions
---

# Printer Versions

The U1 comes with two mainboards. `S60klipper` reads the chip model of the main MCU and picks the Klipper config.
`S99firmware-config` does the same check and creates a flag file, so features can tell the mainboards apart.

| Flag | Main MCU | Klipper config | X, Y and Z drivers |
|---|---|---|---|
| `/var/run/printer-v1` | Any other, such as `stm32f103xe` | `printer.cfg` | TMC2240 (X, Y), TMC2209 (Z) |
| `/var/run/printer-v2` | `gd32h757` | `printer_v2.cfg` | `mclib` |

The chip is the model that `/home/lava/bin/systemUpgrade.sh show-model mcu0` prints. It can differ from the name of the
firmware file: the stock file for `printer-v1` is `at32f403a.bin`.

## When the Flags Exist

- `S99firmware-config` creates one of them each time it starts, before the web interface. Flags are gone after a reboot.
- If the model can't be read, for example because Klipper is stopped and the MCU is off, it retries for about 5 seconds.
  Then it logs a warning and keeps the flag from an earlier start, if any.
- With no flag, features for a single version stay hidden.
- Klipper starts before the flags exist, so don't use them in `klipper.d` hooks.

## Marking a Feature

Set `if_cmd` in the `firmware-config` function to show it only on one version:

```yaml
if_cmd: test -e /var/run/printer-v1
```

Use `printer-v2` for features of the `gd32h757` mainboard. Always test for the flag that must exist, not for the
absence of the other one. Combine it with other conditions using `&&`.

`if_cmd` only hides the setting. It doesn't remove files that the setting already created.

## Changing the Klipper Config

Patches to `printer.cfg` don't apply to `printer_v2.cfg`. Patch both files, and take the pins from each stock file.
Files in `extended/klipper/` load on both, so they must only use sections that exist in both, unless the setting that
creates them is limited to one version.
