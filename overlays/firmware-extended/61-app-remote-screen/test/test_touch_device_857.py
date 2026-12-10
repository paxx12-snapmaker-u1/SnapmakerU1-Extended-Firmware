#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
"""Behavioural test for Paxx issue #857.

The remote screen always sent touches to /dev/input/event0, which assumes
the touchscreen is the first input device. If a USB HID device is plugged
in at boot it enumerates first and takes that slot; the touchscreen
(tlsc6x_touch) moves to event2 (or another eventN) and remote clicks do
nothing while /screen/touch still returns 200 ok.

The fix (05-resolve-touch-device-by-name.patch, applied by this harness
to a throwaway copy of fb-http.py with the repo's own patch command)
resolves the touchscreen by its kernel name via
/sys/class/input/event*/device/name instead of assuming event0.

Usage (no printer needed, stdlib only)::

    python3 test_touch_device_857.py [--expect-buggy]

Default mode tests the PATCHED file: every check must pass.
``--expect-buggy`` tests the PRISTINE file instead, with the expectations
inverted for the bug-related checks: it exits 0 only if the bug
reproduces exactly as reported (touch lands on event0, the USB keyboard,
and /touch still answers ok). That is the negative control proving this
harness catches the bug instead of rubber-stamping any file.

The fake input trees below mirror the kernel logs in #857 verbatim:
event0 = Waveshare RP2040-Zero Keyboard, event1 = ... Mouse,
event2 = tlsc6x_touch.
"""

import importlib.util
import os
import shutil
import struct
import subprocess
import sys
import tempfile
from io import BytesIO

# ---------------------------------------------------------------- paths

TEST_DIR = os.path.dirname(os.path.abspath(__file__))
OVERLAY_DIR = os.path.dirname(TEST_DIR)
REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(OVERLAY_DIR)))
PATCH = os.path.join(OVERLAY_DIR, "patches",
                     "05-resolve-touch-device-by-name.patch")
PRISTINE = os.path.join(REPO_ROOT, "deps", "screen-apps", "apps",
                        "fb-http", "fb-http.py")

# evdev constants (same values as fb-http.py)
EV_ABS = 0x03
ABS_MT_POSITION_X = 0x35  # 53
ABS_MT_POSITION_Y = 0x36  # 54
EVENT_STRUCT = struct.Struct('llHHi')  # struct input_event, 24 bytes


# ---------------------------------------------------------------- helpers

def load_fbhttp(path):
    """Load fb-http.py as a module (PIL is stubbed if unavailable;
    the touch code under test does not use it)."""
    try:
        import PIL  # noqa: F401
    except ImportError:
        import types
        pil = types.ModuleType('PIL')
        image = types.ModuleType('PIL.Image')
        pil.Image = image
        sys.modules['PIL'] = pil
        sys.modules['PIL.Image'] = image
    spec = importlib.util.spec_from_file_location('fbhttp_under_test', path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def apply_patch(pristine, patch, dest_dir):
    """Apply the overlay patch the way create_firmware.sh does:
    patch -F 0 --no-backup-if-mismatch -p1, run inside the rootfs dir."""
    target_dir = os.path.join(dest_dir, 'usr', 'local', 'bin')
    os.makedirs(target_dir, exist_ok=True)
    target = os.path.join(target_dir, 'fb-http.py')
    shutil.copyfile(pristine, target)
    with open(patch, 'rb') as patch_file:
        proc = subprocess.run(
            ['patch', '-F', '0', '--no-backup-if-mismatch', '-p1'],
            stdin=patch_file, cwd=dest_dir,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if proc.returncode != 0:
        raise SystemExit(f"PATCH DID NOT APPLY CLEANLY:\n{proc.stdout}")
    return target


def make_tree(base, names):
    """Build a fake sysfs input tree + fake /dev/input nodes.

    names: {eventN: device-name} e.g. {'event0': '... Keyboard'}.
    Returns (sysfs_dir, dev_dir). Device nodes are empty regular files,
    so os.open(O_WRONLY) succeeds and the EVIOCGABS ioctls fail exactly
    as they would on a wrong device (defaults 1024x600 are kept).
    """
    sysfs = os.path.join(base, 'sys', 'class', 'input')
    dev = os.path.join(base, 'dev', 'input')
    for event, name in names.items():
        name_path = os.path.join(sysfs, event, 'device')
        os.makedirs(name_path, exist_ok=True)
        with open(os.path.join(name_path, 'name'), 'w') as f:
            f.write(name + '\n')
        os.makedirs(dev, exist_ok=True)
        open(os.path.join(dev, event), 'wb').close()
    return sysfs, dev


def read_events(path):
    """Parse a fake device node's bytes into [(type, code, value)]."""
    data = open(path, 'rb').read()
    out = []
    for off in range(0, len(data) - EVENT_STRUCT.size + 1, EVENT_STRUCT.size):
        _sec, _usec, ev_type, code, value = EVENT_STRUCT.unpack_from(data, off)
        out.append((ev_type, code, value))
    return out


class FakeHandler:
    """Minimal stand-in for ScreenHandler to drive handle_touch."""

    def __init__(self, touch_input):
        self.touch_input = touch_input
        self.status = None
        self.wfile = BytesIO()

    def send_response(self, code):
        self.status = code

    def send_header(self, *args):
        pass

    def end_headers(self):
        pass


# ---------------------------------------------------------------- checks

def run_checks(mod, expect_buggy):
    """Run every scenario. Each entry is (name, passed, detail).
    `expect_buggy` inverts the expectations of the bug-related checks
    (the negative control: the pristine file must reproduce the bug)."""
    results = []

    def check(name, got, want, detail=''):
        passed = (got == want)
        results.append((name, passed,
                        f"got {got!r}, want {want!r}" + (f" ({detail})" if detail else '')))

    def resolve(configured):
        # Patched file: resolve by kernel name. Pristine file: the
        # configured --touch device is used as-is (that IS the bug).
        if hasattr(mod, 'resolve_touch_device'):
            return mod.resolve_touch_device(configured)
        return configured

    def dev0(dev):
        return os.path.join(dev, 'event0')

    # --- Scenario A: the issue, verbatim. USB HID takes event0/event1,
    # --- touchscreen is at event2.
    tmp = tempfile.mkdtemp(prefix='touch857-A-')
    sysfs, dev = make_tree(tmp, {
        'event0': 'Waveshare Electronics RP2040-Zero Keyboard',
        'event1': 'Waveshare Electronics RP2040-Zero Mouse',
        'event2': 'tlsc6x_touch',
    })
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    got = resolve(dev0(dev))
    check('A: USB HID first, tlsc6x at event2 -> event2',
          got, os.path.join(dev, 'event0' if expect_buggy else 'event2'))

    # --- Scenario B: no USB device, touchscreen is event0 (old behaviour
    # --- must be unchanged).
    tmp = tempfile.mkdtemp(prefix='touch857-B-')
    sysfs, dev = make_tree(tmp, {'event0': 'tlsc6x_touch'})
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    got = resolve(dev0(dev))
    check('B: no USB device, tlsc6x at event0 -> event0',
          got, dev0(dev))

    # --- Scenario C: one HID device, touchscreen at event1.
    tmp = tempfile.mkdtemp(prefix='touch857-C-')
    sysfs, dev = make_tree(tmp, {
        'event0': 'Waveshare Electronics RP2040-Zero Keyboard',
        'event1': 'tlsc6x_touch',
    })
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    got = resolve(dev0(dev))
    check('C: one HID device, tlsc6x at event1 -> event1',
          got, os.path.join(dev, 'event0' if expect_buggy else 'event1'))

    # --- Scenario D: no touchscreen at all -> configured device unchanged
    # --- (fallback preserves the old behaviour instead of refusing).
    tmp = tempfile.mkdtemp(prefix='touch857-D-')
    sysfs, dev = make_tree(tmp, {
        'event0': 'Waveshare Electronics RP2040-Zero Keyboard',
    })
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    got = resolve(dev0(dev))
    check('D: no touchscreen -> configured event0 (fallback)',
          got, dev0(dev))

    # --- Scenario E: sysfs unreadable -> fallback, no exception.
    mod.SYSFS_INPUT_DIR = os.path.join(tmp, 'does-not-exist')
    mod.INPUT_DEV_DIR = dev
    try:
        got = resolve(dev0(dev))
        check('E: sysfs missing -> configured event0, no crash',
              got, dev0(dev))
    except Exception as e:  # noqa: BLE001 - the point is no exception
        check('E: sysfs missing -> configured event0, no crash',
              f'raised {e!r}', dev0(dev))

    # --- Scenario F: a name file is missing for one event; the scan
    # --- skips it and still finds the touchscreen.
    tmp = tempfile.mkdtemp(prefix='touch857-F-')
    sysfs, dev = make_tree(tmp, {
        'event0': 'Waveshare Electronics RP2040-Zero Keyboard',
        'event2': 'tlsc6x_touch',
    })
    os.remove(os.path.join(sysfs, 'event0', 'device', 'name'))
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    got = resolve(dev0(dev))
    check('F: missing name file skipped, tlsc6x at event2 -> event2',
          got, os.path.join(dev, 'event0' if expect_buggy else 'event2'))

    # --- Scenario G: exact name match only; a lookalike does not match.
    tmp = tempfile.mkdtemp(prefix='touch857-G-')
    sysfs, dev = make_tree(tmp, {'event0': 'tlsc6x_touch2'})
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    got = resolve(dev0(dev))
    check('G: lookalike tlsc6x_touch2 does not match -> fallback',
          got, dev0(dev))

    # --- Scenario H: non-event entries in sysfs are ignored.
    tmp = tempfile.mkdtemp(prefix='touch857-H-')
    sysfs, dev = make_tree(tmp, {'event2': 'tlsc6x_touch'})
    os.makedirs(os.path.join(sysfs, 'mice', 'device'), exist_ok=True)
    with open(os.path.join(sysfs, 'mice', 'device', 'name'), 'w') as f:
        f.write('tlsc6x_touch\n')
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    got = resolve(dev0(dev))
    check('H: non-event sysfs entry ignored, tlsc6x at event2 -> event2',
          got, os.path.join(dev, 'event0' if expect_buggy else 'event2'))

    # --- Scenario I: end to end. A tap in the issue scenario must write
    # --- its events to the touchscreen node (event2) and NOT to event0
    # --- (the USB keyboard). Buggy: the tap lands on event0.
    tmp = tempfile.mkdtemp(prefix='touch857-I-')
    sysfs, dev = make_tree(tmp, {
        'event0': 'Waveshare Electronics RP2040-Zero Keyboard',
        'event1': 'Waveshare Electronics RP2040-Zero Mouse',
        'event2': 'tlsc6x_touch',
    })
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    touch = mod.TouchInput(dev0(dev), 1024, 600)
    touch.tap(512, 300)
    touch.close()
    ev2 = read_events(os.path.join(dev, 'event2'))
    ev0 = read_events(os.path.join(dev, 'event0'))
    x_vals = [v for (t, c, v) in ev2 if t == EV_ABS and c == ABS_MT_POSITION_X]
    y_vals = [v for (t, c, v) in ev2 if t == EV_ABS and c == ABS_MT_POSITION_Y]
    if expect_buggy:
        check('I: tap writes to event0 (the keyboard), not event2',
              (len(ev0) > 0, len(ev2)), (True, 0))
    else:
        check('I: tap writes X=512/Y=300 to event2, event0 untouched',
              (x_vals, y_vals, len(ev0)), ([512], [300], 0))

    # --- Scenario J: late probe. No device exists at startup (open
    # --- fails), the touchscreen appears later; the next tap must find
    # --- it by name instead of staying broken until a restart.
    # --- Buggy: the tap is dropped, nothing is written anywhere.
    tmp = tempfile.mkdtemp(prefix='touch857-J-')
    sysfs = os.path.join(tmp, 'sys', 'class', 'input')
    dev = os.path.join(tmp, 'dev', 'input')
    os.makedirs(sysfs, exist_ok=True)
    os.makedirs(dev, exist_ok=True)
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    touch = mod.TouchInput(dev0(dev), 1024, 600)
    assert touch.fd is None, 'late-probe setup: expected no device at start'
    _s, _d = make_tree(tmp, {'event2': 'tlsc6x_touch'})
    touch.tap(100, 200)
    touch.close()
    ev2 = read_events(os.path.join(dev, 'event2'))
    if expect_buggy:
        check('J: late probe, tap dropped (nothing written)',
              len(ev2), 0)
    else:
        check('J: late probe, tap reaches event2 after it appears',
              len(ev2) > 0, True)

    # --- Scenario K: /touch answers honestly. Device present -> 200 ok;
    # --- no device at all -> 500 error, not the old silent 200 ok.
    tmp = tempfile.mkdtemp(prefix='touch857-K-')
    sysfs, dev = make_tree(tmp, {
        'event0': 'Waveshare Electronics RP2040-Zero Keyboard',
        'event2': 'tlsc6x_touch',
    })
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    touch = mod.TouchInput(dev0(dev), 1024, 600)
    handler = FakeHandler(touch)
    mod.ScreenHandler.handle_touch(handler, 'a=tap&x=10&y=20')
    touch.close()
    body = handler.wfile.getvalue()
    check('K: device present -> 200 ok',
          (handler.status, b'"status":"ok"' in body), (200, True))
    tmp = tempfile.mkdtemp(prefix='touch857-K2-')
    sysfs = os.path.join(tmp, 'sys', 'class', 'input')
    dev = os.path.join(tmp, 'dev', 'input')
    os.makedirs(sysfs, exist_ok=True)
    os.makedirs(dev, exist_ok=True)
    mod.SYSFS_INPUT_DIR = sysfs
    mod.INPUT_DEV_DIR = dev
    touch = mod.TouchInput(dev0(dev), 1024, 600)
    handler = FakeHandler(touch)
    mod.ScreenHandler.handle_touch(handler, 'a=tap&x=10&y=20')
    touch.close()
    body = handler.wfile.getvalue()
    if expect_buggy:
        check('K2: no device -> still 200 ok (the silent lie)',
              (handler.status, b'"status":"ok"' in body), (200, True))
    else:
        check('K2: no device -> 500 error, not fake ok',
              (handler.status, b'"status":"error"' in body), (500, True))

    return results


# ---------------------------------------------------------------- main

def main():
    expect_buggy = '--expect-buggy' in sys.argv[1:]
    if not os.path.isfile(PRISTINE):
        print(f"Pristine fb-http.py not found: {PRISTINE}")
        print("Run: git submodule update --init deps/screen-apps")
        return 2
    if not os.path.isfile(PATCH):
        print(f"Patch not found: {PATCH}")
        return 2

    work = tempfile.mkdtemp(prefix='touch857-patch-')
    if expect_buggy:
        target = PRISTINE
        print(f"Negative control: testing PRISTINE {PRISTINE}")
    else:
        target = apply_patch(PRISTINE, PATCH, work)
        print(f"Testing PATCHED {target}")
        print(f"(patch {os.path.basename(PATCH)} applied with "
              f"patch -F 0 --no-backup-if-mismatch -p1)")

    mod = load_fbhttp(target)
    if not expect_buggy and not hasattr(mod, 'resolve_touch_device'):
        print("FAIL: patched file has no resolve_touch_device()")
        return 1
    if expect_buggy and hasattr(mod, 'resolve_touch_device'):
        print("FAIL: pristine file unexpectedly has resolve_touch_device()")
        return 1

    results = run_checks(mod, expect_buggy)
    failed = 0
    for name, passed, detail in results:
        print(f"{'PASS' if passed else 'FAIL'}  {name}  [{detail}]")
        failed += 0 if passed else 1
    print(f"{len(results) - failed}/{len(results)} checks passed "
          f"({'buggy' if expect_buggy else 'patched'} mode)")
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
