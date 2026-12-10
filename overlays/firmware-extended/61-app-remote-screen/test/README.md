# Remote screen touch-device test (Paxx issue #857)

`test_touch_device_857.py` is a stdlib-only behavioural harness for the
touchscreen lookup in `fb-http.py`. It needs no printer: it builds fake
`/sys/class/input` trees (with the exact device names from the kernel
logs in #857) and fake `/dev/input/eventN` nodes, loads the real
`fb-http.py`, and drives the real `TouchInput` and `/touch` handler.

Run it from this directory:

```bash
# Patched file (the harness applies
# ../patches/05-resolve-touch-device-by-name.patch itself, with the
# repo's own patch command, to a throwaway copy of fb-http.py):
python3 test_touch_device_857.py
# -> 12/12 checks passed (patched mode)

# Negative control: the pristine file, expectations inverted:
python3 test_touch_device_857.py --expect-buggy
# -> 12/12 checks passed (buggy mode)
```

Exit code 0 means every check behaved as expected for that mode. The
pristine file must reproduce the bug exactly (tap lands on event0, the
USB keyboard, and `/touch` still answers 200 ok with no device at all);
if it does not, the harness is not catching the bug.

Requires the `screen-apps` submodule to be checked out
(`git submodule update --init deps/screen-apps` from the repo root),
because that is the pristine `fb-http.py` the patch is generated from.

## Scenarios

| # | Setup | Expected (patched) |
|---|-------|--------------------|
| A | USB keyboard event0, mouse event1, `tlsc6x_touch` event2 (the issue, verbatim) | resolves to event2 |
| B | No USB device, `tlsc6x_touch` event0 | event0 (old behaviour unchanged) |
| C | One HID device, `tlsc6x_touch` event1 | event1 |
| D | No touchscreen at all | configured device (fallback, no refusal) |
| E | sysfs unreadable | configured device, no exception |
| F | A `device/name` file missing for one event | skipped, touchscreen still found |
| G | Lookalike name `tlsc6x_touch2` only | no match, fallback |
| H | Non-`event*` sysfs entry named `tlsc6x_touch` | ignored |
| I | End to end: tap in scenario A | X/Y events land in event2, event0 untouched |
| J | Late probe: no device at startup, touchscreen appears later | next tap reaches it, no restart needed |
| K | `/touch` with a device present / with no device at all | 200 ok / 500 error (not fake ok) |

## Notes

- The harness never touches the real `/dev/input` or `/sys`: the module
  globals `SYSFS_INPUT_DIR` / `INPUT_DEV_DIR` are repointed at the fake
  trees, and the fake device nodes are regular files (so `os.open`
  succeeds and the `EVIOCGABS` ioctls fail exactly as on a wrong
  device, keeping the 1024x600 defaults).
- `test/run.sh` is the older hardware test (copies the overlay to a
  printer over SSH); it is unrelated to this harness.
