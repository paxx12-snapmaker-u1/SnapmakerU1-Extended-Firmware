# Second-row mod

This experimental mod adds 1 to 4 extra physical toolheads to Extended
Firmware. Build it with:

```bash
./dev.sh make build PROFILE=extended-secondrow
```

The feature is disabled after installation. In **Firmware Config**, run
**Second row: detect heads**, check `extended/second_row.cfg`, then choose the
wiring level under **Second row toolheads (T4-T7)**.

## Contents

- `11-patch-klipper/`: changes the PAXX 12 2.2.0 Klipper host tree from the
  fixed 4-tool assumptions to the configured physical-tool count.
- `50-feature-second-row/`: generates the `T4`-`T7` and rack-lift Klipper
  configs at boot, exposes the settings in Firmware Config, and stores the
  lift Pico firmware in the image.

The mod does not add heads to the stock touchscreen, Snapmaker apps, or
HelixScreen. Klipper and the web UIs can use the configured extra tools.

## Lift firmware

The root filesystem includes
`u1-klipper-2.2.0-rp2350.uf2` for a Raspberry Pi Pico 2. It is built from
Snapmaker `u1-klipper` revision `ec74215` with the RP2350 port at the upstream
Klipper revision `14c105b86`.

`50-feature-second-row/lift/build_firmware.sh` and
`50-feature-second-row/lift/rp2350.config` reproduce that firmware. The build
needs Git, `make`, Python 3, `gcc-arm-none-eabi`, and
`libnewlib-arm-none-eabi`.

## Safety and limits

This feature moves the bed, carriage, tool rack, and motor-driven lift. Check
the configured holder positions, lift travel, switch pins, lock angles, and
motor direction with the rack unloaded before enabling it on a printer. A
missing head or Pico prevents Klipper from starting while the generated
configs are enabled.

The Klipper patch is specific to the PAXX 12 stock 2.2.0 base. Future firmware
updates must verify and rebase the patch before building this profile.

## Test

```bash
python3 overlays/mods/secondrow/50-feature-second-row/test/second_row_test.py
```
