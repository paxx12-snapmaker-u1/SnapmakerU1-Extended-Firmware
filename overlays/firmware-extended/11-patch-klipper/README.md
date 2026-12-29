# This overlay integrates upstream klipper changes

## Upstream commits:

1. [resonance_tester: Fix chips selection, add accel_per_hz selection](https://github.com/Klipper3d/klipper/commit/6d1256ddc)
2. [toolhead: Use delta_v2 when calculating centripetal force](https://github.com/Klipper3d/klipper/commit/8291788f4)
3. [toolhead: Remove arbitrary constants controlling junction deviation](https://github.com/Klipper3d/klipper/commit/847331260)
4. [resonance_tester: Added a new sweeping_vibrations resonance test method](https://github.com/Klipper3d/klipper/commit/16b4b6b30)
5. [toolhead: Reduce LOOKAHEAD_FLUSH_TIME to 0.150 seconds](https://github.com/Klipper3d/klipper/commit/16fc46fe5)
6. snapmaker: Fix self.test references after upstream refactor

## How patches were generated

These patches were generated from the `snapmaker-lava/snapmaker-klipper` repository
on the `patches-v1.1.0` branch. The commit order and details follow the cherry-pick
sequence documented in `snapmaker-lava/snapmaker-klipper/SUMMARY.md`.

To regenerate patches, use `git format-patch` on each commit from snapmaker-klipper,
excluding docs/ directory changes to keep patches minimal and focused on code changes.

## Formatting of patches

Patches are ordered per SUMMARY.md, stripped of docs/ changes, and minimal amount of
amendments are done to make them as close to upstream as possible.

## U1 fix: Top Cover detection at startup

After a Klipper `RESTART`, the touchscreen can report a disconnected Top Cover
because it reads the initial `power_detected=False` before the first stable
ADC reading. `09_purifier_startup_detection.patch` makes `purifier.py` wait
during `klippy:connect` for `power_det_debounce_threshold` consecutive readings
to agree. This can delay `ready` even when the cover is absent. Runtime
detection and fan control are unchanged.

The matching config patch sets `power_det_startup_timeout: 3.0` in `[purifier]`
in both `printer.cfg` and `printer_v2.cfg`. Existing configs without this
setting use the same 3-second default. The allowed range is 0–10 seconds;
set it to `0` to skip the wait. On timeout, Klipper logs a warning and
continues without overriding the detector.
