#!/usr/bin/env python3
"""Behavioural test for the print_task_config nozzle-diameter check.

Loads the REAL print_task_config.py (patched or stock) with stubbed
Klipper objects and drives cmd_SET_PRINT_TASK_PARAMETERS through the
cases that matter for issue #773 (mixed nozzle sizes blocked by a
hardcoded [0]):

  1. mixed nozzles, correctly configured (0.4 on T1-T3 + 0.8 on T4)
     -> must PASS on the patched module, FAILS on stock with
     "f3_0.4 != e3_0.8"
  2. uniform 0.4 mm everywhere -> must PASS on both
  3. genuine mismatch on T4 (file 0.4, hardware 0.8) -> must FAIL on
     both, naming f3_0.4 != e3_0.8
  4. genuine mismatch on T1 (file 0.8, hardware 0.4) -> must FAIL on
     both, naming f0_0.8 != e0_0.4
  5. mixed nozzles, only T4 used -> must PASS on patched, FAILS on
     stock (the [0] bug bites even when the only used extruder is not T1)
  6. mixed nozzles reversed (0.8 on T1 + 0.4 on T2-T4) -> must PASS on
     patched, FAILS on stock
  7. mismatch on an UNUSED extruder -> must PASS on both (the check
     only covers extruders_used)
  8. no NOZZLE_DIAMETER_LIST given -> must PASS on both (check skipped)

Usage:
    python3 print_task_config_nozzle_test.py <path/to/print_task_config.py> [--mode patched|stock]

--mode selects which expectation set to check (default: patched).
Exit code 0 when every case behaves as expected for that mode.

Stdlib only. No printer needed.
"""

import copy
import importlib
import logging
import os
import shutil
import sys
import tempfile

logging.disable(logging.CRITICAL)


class GcmdError(Exception):
    def __init__(self, message="", **kw):
        super().__init__(message)
        self.message = message
        self.code = kw.get("code")


class FakeGcmd:
    def __init__(self, params):
        self.params = params

    def get_raw_command_parameters(self):
        return ""

    def get(self, name, default=None):
        return self.params.get(name, default)

    def get_int(self, name, default=None, minval=None, maxval=None):
        v = self.params.get(name, default)
        return default if v is None else int(v)

    def get_float(self, name, default=None, minval=None, maxval=None):
        v = self.params.get(name, default)
        return default if v is None else float(v)

    def error(self, message="", **kw):
        raise GcmdError(message, **kw)


class FakeExtruder:
    def __init__(self, nozzle_diameter):
        self.nozzle_diameter = nozzle_diameter
        self.nozzle_volume_type = "standard"


class FakeGcode:
    def register_command(self, name, fn):
        pass


class FakeWebhooks:
    def register_endpoint(self, name, fn):
        pass


class FakeFilamentParams:
    def is_allow_to_print(self, *args):
        return True


class FakePrinter:
    def __init__(self, hw_diameters, tmpdir):
        self._extruders = [FakeExtruder(d) for d in hw_diameters]
        self._tmpdir = tmpdir

    def get_reactor(self):
        return object()

    def get_snapmaker_config_dir(self):
        return self._tmpdir

    def load_snapmaker_config_file(self, path, default):
        return copy.deepcopy(default)

    def update_snapmaker_config_file(self, path, config, default):
        return True

    def register_event_handler(self, event, fn):
        pass

    def lookup_object(self, name, default=None):
        if name == "gcode":
            return FakeGcode()
        if name == "webhooks":
            return FakeWebhooks()
        if name == "extruder":
            return self._extruders[0]
        if name.startswith("extruder") and name[len("extruder"):].isdigit():
            return self._extruders[int(name[len("extruder"):])]
        return default


class FakeConfig:
    def __init__(self, printer):
        self._printer = printer

    def get_printer(self):
        return self._printer


def load_module(ptc_path):
    """Load print_task_config.py as a real module (with its relative
    `from . import filament_feed` import satisfied by a stub)."""
    tmpdir = tempfile.mkdtemp(prefix="ptc_harness_")
    pkg = os.path.join(tmpdir, "harness_klippy", "extras")
    os.makedirs(pkg)
    open(os.path.join(tmpdir, "harness_klippy", "__init__.py"), "w").close()
    open(os.path.join(pkg, "__init__.py"), "w").close()
    open(os.path.join(pkg, "filament_feed.py"), "w").write("# stub\n")
    shutil.copy(ptc_path, os.path.join(pkg, "print_task_config.py"))
    sys.path.insert(0, tmpdir)
    try:
        return importlib.import_module("harness_klippy.extras.print_task_config")
    finally:
        sys.path.pop(0)


def run_case(ptc, name, file_dia, hw_dia, used_g, expect, expect_msg=None):
    """expect is 'pass' or 'fail'. Returns (ok, detail)."""
    tmpdir = tempfile.mkdtemp(prefix="ptc_cfg_")
    try:
        printer = FakePrinter(hw_dia, tmpdir)
        obj = ptc.PrintTaskConfig(FakeConfig(printer))
        # _ready() is never called in this harness; the compatibility
        # check after the nozzle check needs a filament_param object.
        obj.filament_param_obj = FakeFilamentParams()
        params = {}
        if file_dia is not None:
            params["NOZZLE_DIAMETER_LIST"] = "[" + ", ".join(
                repr(d) for d in file_dia) + "]"
        params["FILAMENT_USED_G"] = "[" + ", ".join(
            repr(g) for g in used_g) + "]"
        try:
            obj.cmd_SET_PRINT_TASK_PARAMETERS(FakeGcmd(params))
        except GcmdError as e:
            if expect == "pass":
                return False, f"raised unexpectedly: {e.message}"
            if expect_msg is not None and expect_msg not in e.message:
                return False, (f"failed, but message was {e.message!r}, "
                               f"expected it to contain {expect_msg!r}")
            if e.code != 14:
                return False, (f"failed with code {e.code}, "
                               f"expected code 14 (nozzle mismatch)")
            return True, f"failed as expected: {e.message}"
        if expect == "fail":
            return False, "passed, but a nozzle mismatch error was expected"
        return True, "passed"
    finally:
        shutil.rmtree(tmpdir, ignore_errors=True)


CASES = [
    # (name, file diameters, hw diameters, FILAMENT_USED_G,
    #  patched expectation, stock expectation, expected message on fail)
    ("mixed 0.4/0.4/0.4/0.8, all used",
     [0.4, 0.4, 0.4, 0.8], [0.4, 0.4, 0.4, 0.8], [10.0, 10.0, 10.0, 10.0],
     "pass", "fail", "f3_0.4 != e3_0.8"),
    ("uniform 0.4, all used",
     [0.4, 0.4, 0.4, 0.4], [0.4, 0.4, 0.4, 0.4], [10.0, 10.0, 10.0, 10.0],
     "pass", "pass", None),
    ("genuine mismatch on T4 (file 0.4, hw 0.8)",
     [0.4, 0.4, 0.4, 0.4], [0.4, 0.4, 0.4, 0.8], [10.0, 10.0, 10.0, 10.0],
     "fail", "fail", "f3_0.4 != e3_0.8"),
    ("genuine mismatch on T1 (file 0.8, hw 0.4)",
     [0.8, 0.4, 0.4, 0.4], [0.4, 0.4, 0.4, 0.4], [10.0, 10.0, 10.0, 10.0],
     "fail", "fail", "f0_0.8 != e0_0.4"),
    ("mixed 0.4/0.4/0.4/0.8, only T4 used",
     [0.4, 0.4, 0.4, 0.8], [0.4, 0.4, 0.4, 0.8], [0.0, 0.0, 0.0, 10.0],
     "pass", "fail", "f3_0.4 != e3_0.8"),
    ("mixed reversed 0.8/0.4/0.4/0.4, all used",
     [0.8, 0.4, 0.4, 0.4], [0.8, 0.4, 0.4, 0.4], [10.0, 10.0, 10.0, 10.0],
     "pass", "fail", "f1_0.8 != e1_0.4"),
    ("mismatch on UNUSED T4 ignored",
     [0.4, 0.4, 0.4, 0.4], [0.4, 0.4, 0.4, 0.8], [10.0, 10.0, 10.0, 0.0],
     "pass", "pass", None),
    ("no NOZZLE_DIAMETER_LIST given",
     None, [0.4, 0.4, 0.4, 0.8], [10.0, 10.0, 10.0, 10.0],
     "pass", "pass", None),
]


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help"):
        print(__doc__)
        return 2
    mode = "patched"
    if "--mode" in sys.argv:
        mode = sys.argv[sys.argv.index("--mode") + 1]
    if mode not in ("patched", "stock"):
        print(f"unknown --mode {mode!r} (patched|stock)")
        return 2

    ptc = load_module(sys.argv[1])
    passes = failures = 0
    for name, file_dia, hw_dia, used_g, exp_patched, exp_stock, msg in CASES:
        expect = exp_patched if mode == "patched" else exp_stock
        ok, detail = run_case(ptc, name, file_dia, hw_dia, used_g, expect, msg)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}: {detail}")
        if ok:
            passes += 1
        else:
            failures += 1
    print(f"\n{'OK' if failures == 0 else 'FAILED'}  "
          f"{passes} passed, {failures} failed (mode={mode})")
    return 0 if failures == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
