---
title: Skew Correction
---

# Skew Correction

The U1 Klipper build includes Klipper's `skew_correction` module (`klippy/extras/skew_correction.py` in [Snapmaker/u1-klipper](https://github.com/Snapmaker/u1-klipper)). With the extended firmware you can enable it from `extended/klipper/` and load it at the start of each print with a [print hook](klipper_hooks.md).

## Measure

Create `extended/klipper/skew_correction.cfg` with only this line and restart Klipper:

```cfg
[skew_correction]
```

This loads the module with no correction and adds the skew commands. Print a skew calibration square and measure the diagonals `AC` and `BD` and the side `AD` with calipers, as described in the Klipper [skew correction guide](https://www.klipper3d.org/Skew_Correction.html). Then run this in the console with your numbers in mm:

```
CALC_MEASURED_SKEW AC=141.6 BD=141.1 AD=100.0
```

It prints the skew in radians and degrees and changes nothing.

## Configure

Add a profile with the radians value in `xy_skew`, and the hooks, to the same file:

```cfg
[skew_correction]

[skew_correction u1]
xy_skew: 0.003537
xz_skew: 0
yz_skew: 0

[gcode_macro _PRINT_START_SKEW]
gcode:
    SKEW_PROFILE LOAD=u1

[gcode_macro _PRINT_END_SKEW]
gcode:
    SET_SKEW CLEAR=1

[gcode_macro _CANCEL_PRINT_SKEW]
gcode:
    SET_SKEW CLEAR=1
```

Restart Klipper. The correction is on from the end of `PRINT_START` until the start of `PRINT_END` or `CANCEL_PRINT`. Run `GET_CURRENT_SKEW` during a print to check it.

## Notes

- Use `SKEW_PROFILE LOAD` in the hook, not `SET_SKEW XY=...`. In the U1 module, `SET_SKEW XY=...` does not reset the `gcode_move` position, so the next move that does not name both `X` and `Y` can shift the head in X. `SKEW_PROFILE LOAD` and `SET_SKEW CLEAR=1` do reset it
- Tool changes in `extruder.py` move the head with `toolhead.manual_move`, which skips the `gcode_move` transforms, so those moves are not corrected
- On a print error `[virtual_sdcard]` runs `CANCEL_PRINT` (`on_error_gcode` in `fluidd.cfg`), so the cancel hook clears the correction. A paused print keeps it
- To measure again, remove the `_PRINT_START_SKEW` macro, restart Klipper and print the square

## See also

- [Klipper and Moonraker Custom Includes](klipper_includes.md)
- [Klipper Print Hooks](klipper_hooks.md)
