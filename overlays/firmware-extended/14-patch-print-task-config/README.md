# 14-patch-print-task-config

Patches to stock `klippy/extras/print_task_config.py` — the print-task
validation that runs at the start of every print
(`SET_PRINT_TASK_PARAMETERS`). This series is separate from
`13-patch-rfid` (RFID behaviour) and `11-patch-klipper` (upstream Klipper
backports): the fixes here are Paxx-original corrections to stock
Snapmaker print-task logic, not RFID features and not upstream commits.

Base: stock Snapmaker `u1-klipper` as shipped in firmware `2.1.2.159`
(`vars.mk`).

## Patch set in `patches/`

- `01-fix-nozzle-diameter-index.patch`
  - Fixes [#773](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/issues/773):
    mixed nozzle sizes blocked by a hardcoded index `[0]`.
  - In `cmd_SET_PRINT_TASK_PARAMETERS`, the nozzle-diameter check loops
    `for i in range(PHYSICAL_EXTRUDER_NUM)` but compared
    `tmp_print_task_config_2['nozzle_diameter'][0]` — toolhead 1's
    configured diameter — against every toolhead's actual diameter.
    Any multi-toolhead print with different nozzle sizes (e.g. 0.4 mm
    on T1–T3 + 0.8 mm on T4) aborted at print start with
    `nozzle diameter mismatch: f3_0.4 != e3_0.8`, even when correctly
    configured.
  - The patch changes `[0]` to `[i]` in the comparison and in the error
    message, so each toolhead is checked against its own configured
    diameter. The sibling volume-type check directly below already
    uses `[i]`, which confirms `[0]` was a bug, not a design choice.
  - `nozzle_diameter` is a per-extruder list
    (`DEFAULT_PRINT_TASK_CONFIG_2`, length `LOGICAL_EXTRUDER_NUM` = 32,
    populated per index from `NOZZLE_DIAMETER_LIST`), and the loop only
    runs `i` in `0..3`, so `[i]` cannot index out of range.
  - Behaviour for correct setups is unchanged: a genuine mismatch on
    any toolhead still raises the same error (code 14), now naming the
    right configured diameter for that toolhead.

## Tests

`test/print_task_config_nozzle_test.py` is a stdlib-only harness that
loads the real (patched or stock) `print_task_config.py` with stubbed
Klipper objects and drives `SET_PRINT_TASK_PARAMETERS` through the
cases that matter — mixed nozzles passing, uniform nozzles passing, and
genuine mismatches still failing. No printer needed. See
`test/README.md`.
