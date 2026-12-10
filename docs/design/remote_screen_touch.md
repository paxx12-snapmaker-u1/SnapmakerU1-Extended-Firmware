# Remote screen touch device (`fb-http`)

How the remote screen finds the printer's touchscreen, and why it must
not assume an event number.

## Where it lives

- Daemon: `/usr/local/bin/fb-http.py` (installed by overlay
  `61-app-remote-screen`'s pre-script from `deps/screen-apps`,
  `screen-apps` @ `2268a97`; patched by
  `61-app-remote-screen/patches/05-resolve-touch-device-by-name.patch`).
- Service: `/etc/init.d/S99fb-http` (overlay `61-app-remote-screen`
  `root/`), which passes `--touch /dev/input/event0`.
- Proxy: `/screen/touch` in `root/etc/nginx/fluidd.d/remote-screen.conf`
  forwards to `127.0.0.1:8092/touch`.

## The bug (#857)

The touchscreen's `/dev/input/eventN` number depends on enumeration
order at boot. With no USB device attached, the touchscreen
(`tlsc6x_touch`, I2C, probes ~5 s after boot) is `event0`. With a USB
HID device attached (the reporter used a Waveshare RP2040-Zero, which
presents as HID keyboard + mouse), the USB devices enumerate first
(~3 s) and take `event0`/`event1`, so the touchscreen becomes `event2`:

```
input: Waveshare Electronics RP2040-Zero Keyboard .../input/input0
input: Waveshare Electronics RP2040-Zero Mouse .../input/input1
input: tlsc6x_touch .../input/input2
```

The old code opened whatever `--touch` said (`event0`) once at startup
and wrote the tap events there. Writing to the keyboard's node succeeds
at the `write(2)` level, so nothing failed visibly: the stream kept
updating and `POST /touch` returned `200 {"status":"ok",...}` while
every click vanished. The touchscreen was never even opened.

## Behaviour after the fix

Three invariants (all enforced by the `05-...` patch, Paxx issue #857):

1. **The touchscreen is resolved by kernel name, not event number.**
   `resolve_touch_device()` scans `/sys/class/input/event*/device/name`
   for exactly `tlsc6x_touch` and returns the matching
   `/dev/input/eventN`. The scan reads sysfs (always present, kernel
   provided) rather than `/dev/input/by-path`, whose symlink names for
   this I2C device were not verified and depend on udev naming. The
   match is exact: a lookalike name (e.g. `tlsc6x_touch2`) does not
   match, and non-`event*` sysfs entries are ignored.
2. **A missing touchscreen never stops the service.** If no device
   matches, or sysfs cannot be read, the configured `--touch` value is
   used unchanged (the old behaviour). The daemon still starts, still
   serves snapshots, and logs which device it fell back to.
3. **The lookup is retried, and failure is reported honestly.** The
   touchscreen is re-resolved on every (re)open, and each touch entry
   point retries the open when no device is open — so a touchscreen
   whose driver probes after `fb-http` starts is picked up by the next
   tap instead of staying broken until a service restart. And
   `POST /touch` returns `500 {"status":"error","message":"touch
   device not available"}` when no touch device is open, instead of
   the old unconditional 200 ok. The web UI ignores the response body,
   so this changes no working flow; it only stops lying about a click
   that went nowhere.

Deliberately unchanged: the `--touch` default (`/dev/input/event0`,
still the fallback), the event bytes written per tap/down/move/up, the
touch scaling (still from `EVIOCGABS`, defaults 1024x600), the snapshot
path, and `S99fb-http` itself.

## What is NOT fixed

- A USB HID device plugged in *after* boot does not renumber the
  already-open touchscreen node; only the boot-time enumeration order
  matters, which is what this fix addresses.
- If a future hardware revision uses a different touchscreen controller
  (a different kernel name than `tlsc6x_touch`), the lookup falls back
  to the configured device — the old behaviour — and the name needs
  adding to `TOUCH_DEVICE_NAME`. There is no such revision known today.

## Verification

`61-app-remote-screen/test/test_touch_device_857.py` (stdlib only, no
printer): 12/12 checks on the patched file, and 12/12 on the pristine
file with inverted expectations as the negative control (the pristine
file reproduces the bug exactly: taps land on event0 and `/touch`
still answers ok with no device). See `test/README.md`.

**Not verified:** no live printer test was possible. This was not
flashed to a printer, the service was not started on real hardware, and
the end-to-end path (USB HID attached at boot, remote click reaches the
physical touchscreen) is reasoned from the kernel logs in #857 plus the
harness, not tested on hardware.
