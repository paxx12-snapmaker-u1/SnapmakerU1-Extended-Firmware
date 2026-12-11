#!/usr/bin/env python3
"""Behavioural harness for #706 (hood exhaust fan comes on at end of print).

Drives the REAL code through the reporter's exact end-of-print sequence,
with no live printer and no flashing. Stdlib only.

    python3 test_exhaust_fan_706.py [--stock DIR]

The stock files come from the 2.1.2.159 extraction (``--stock`` is the
directory holding ``rootfs.original``; default
``<repo>/tmp/extracted-2.1.2``). The harness:

  1. Builds two printer.cfg trees from the stock file with the repo's
     exact patch command (``patch -F 0 --no-backup-if-mismatch -p1``):
     overlay 41 patch 01 only (the mapping present -- the bug), and
     patches 01 + 02 (the mapping removed -- the fix). It checks the
     resulting ``[fan]`` sections: the fixed tree has ``aux_cool_fan_id:
     2`` and no ``exhaust_fan`` / ``exhaust_fan_id`` lines.
  2. Loads the REAL stock ``klippy/extras/fan.py`` (pulse_counter
     stubbed) and builds a real ``PrinterFan`` from each tree's ``[fan]``
     section, so the ``M106`` fan-id resolution under test is Klipper's
     own code reading the real config.
  3. Loads the REAL overlay-41-patched ``purifier.py`` (klipper patch 01
     applied with the exact command; it imports only stdlib) and drives
     its real ``_setup_hot_chamber_mode`` / ``_setup_idle_mode`` /
     ``set_exhaust_fan_speed`` / ``set_inner_fan_speed`` methods on a
     hand-built ``Purifier`` object, with the ``[fan_generic]`` fans
     wired through the real ``PurifierFanRouter`` exactly as
     ``Purifier.__init__`` wires them. The wrapped fan.Fan is a stub
     that records speeds (no MCU), and the power-enable pin call is a
     stub that records it was invoked -- both are hardware, out of
     scope; everything else is the real code.
  4. Replays the reporter's G-code sequence (``_ASA_10m10s.gcode``,
     attached to #706): start G-code ``SET_PURIFIER_MODE MODE=3
     DESIRE_TEMP=45 FAN_SPEED=0.6 DELAY_OFF=600``, then ``PRINT_END``
     (``SET_PURIFIER_MODE MODE=0``), then the trailing ``M106 P3 S178``.

Checks, per tree:

  * patched (01+02): ``M106 P3`` answers "M106: Unsupported fan ID: 3",
    the exhaust fan stays at 0, its delay-off timer is never cancelled,
    and the circulation fan's 600 s post-print delay-off stays armed.
  * unpatched (01 only): the same sequence drives the exhaust fan to
    178/255 (~0.698) and cancels its delay-off timer -- the harness
    reproduces the reported bug exactly. This is the negative control:
    if the fixed tree behaved like the unpatched tree, the fixed
    checks fail; if the unpatched tree behaved fixed, the buggy
    checks fail.

Also checked on both trees: ``M106 P2`` still drives the cavity/aux
fan (untouched), and on the fixed tree the manual path
``SET_FAN_SPEED FAN=exhaust_fan`` still sets the exhaust fan through
the router (the mapping removal only takes away raw ``M106 P<n>``
addressing, not the purifier's own controls).

Run:  python3 test_exhaust_fan_706.py [--stock DIR]
Exit 0 = all pass. No arguments besides --stock, no network, no root.
"""

import configparser
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import types

HERE = os.path.dirname(os.path.abspath(__file__))
OVERLAY_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(
    os.path.dirname(os.path.dirname(OVERLAY_DIR)))
PATCHES_DIR = os.path.join(
    OVERLAY_DIR, "patches", "home", "lava", "origin_printer_data", "config")
KLIPPER_PATCHES_DIR = os.path.join(
    OVERLAY_DIR, "patches", "home", "lava", "klipper")
DEFAULT_STOCK = os.path.join(REPO_DIR, "tmp", "extracted-2.1.2")

FAILURES = []
PASSES = [0]


def check(label, cond, detail=""):
    if cond:
        PASSES[0] += 1
        print("  PASS  %s" % label)
    else:
        FAILURES.append(label)
        print("  FAIL  %s  %s" % (label, detail))


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def apply_patch(patchfile, workdir):
    """Apply one patch with the exact flags create_firmware.sh uses."""
    with open(patchfile, "rb") as fh:
        patch_bytes = fh.read()
    proc = subprocess.run(["patch", "-F", "0", "--no-backup-if-mismatch",
                           "-d", workdir, "-p1"],
                          input=patch_bytes, capture_output=True)
    return proc.returncode == 0, proc.stdout + proc.stderr


# ---------------------------------------------------------------------------
# Fake Klipper surfaces (reactor, pins, gcode, config) -- minimal, and only
# for the objects the real code under test needs.
# ---------------------------------------------------------------------------
class FakeReactor:
    NEVER = float("inf")
    NOW = 0.0

    def __init__(self):
        self.now = 1000.0
        self.timers = {}       # timer id -> armed "when"
        self.timer_calls = []  # (timer id, when) in call order

    def monotonic(self):
        return self.now

    def update_timer(self, timer, when):
        self.timers[timer] = when
        self.timer_calls.append((timer, when))


class FakeMcu:
    def estimated_print_time(self, system_time):
        return system_time


class FakeFan:
    """Stands in for fan.Fan behind the real PurifierFanRouter: records
    every speed it is given, nothing else (no MCU, no PWM)."""

    def __init__(self):
        self.last_fan_value = 0.0
        self.speed_calls = []

    def set_speed(self, print_time, value):
        self.last_fan_value = value
        self.speed_calls.append((print_time, value))

    def set_speed_from_command(self, value, control_enable=True):
        # Stub of fan.Fan.set_speed_from_command: the real one computes
        # a print_time from the reactor and calls set_speed. The harness
        # only needs the value to land, so record it directly. (The
        # exhaust/inner fans never reach this: the real PurifierFanRouter
        # intercepts set_speed_from_command for them.)
        self.set_speed(0.0, value)

    def get_mcu(self):
        return FakeMcu()

    def get_status(self, eventtime):
        return {"speed": self.last_fan_value, "rpm": 3000}


class FakeFanGeneric:
    def __init__(self, fan):
        self.fan = fan

    def get_status(self, eventtime):
        return self.fan.get_status(eventtime)


class FakeGcmd:
    def __init__(self, params=None):
        self.params = params or {}
        self.responses = []

    def _get(self, name, default, minval, maxval, cast):
        v = self.params.get(name, default)
        if v is None:
            return None
        v = cast(v)
        if minval is not None and v < minval:
            raise ValueError("%s %r below min %r" % (name, v, minval))
        if maxval is not None and v > maxval:
            raise ValueError("%s %r above max %r" % (name, v, maxval))
        return v

    def get_int(self, name, default=None, minval=None, maxval=None):
        return self._get(name, default, minval, maxval, int)

    def get_float(self, name, default=None, minval=None, maxval=None):
        return self._get(name, default, minval, maxval, float)

    def respond_info(self, msg):
        self.responses.append(msg)


class FakeGcode:
    def __init__(self):
        self.commands = {}

    def register_command(self, name, func, desc=None):
        self.commands[name] = func

    def register_mux_command(self, *a, **k):
        pass


class FakeWebhooks:
    def register_endpoint(self, *a, **k):
        pass

    def register_mux_endpoint(self, *a, **k):
        pass


class FakePwmPin:
    def setup_max_duration(self, v):
        pass

    def setup_cycle_time(self, *a):
        pass

    def setup_start_value(self, *a):
        pass

    def get_mcu(self):
        return FakeMcu()


class FakePins:
    def setup_pin(self, kind, pin):
        return FakePwmPin()


class FakePrinter:
    def __init__(self, reactor, generics):
        self._reactor = reactor
        self._generics = generics
        self._gcode = FakeGcode()
        self._webhooks = FakeWebhooks()
        self._pins = FakePins()
        self.event_handlers = {}
        self.config_file_updates = []

    def get_reactor(self):
        return self._reactor

    def lookup_object(self, name, default=None):
        if name == "gcode":
            return self._gcode
        if name == "webhooks":
            return self._webhooks
        if name == "pins":
            return self._pins
        return self._generics.get(name, default)

    def register_event_handler(self, event, cb):
        self.event_handlers[event] = cb

    def update_snapmaker_config_file(self, path, info, default):
        self.config_file_updates.append((path, dict(info)))


class FakeConfig:
    """Klipper ConfigParser surface for one section, read from the real
    parsed printer.cfg. Values are the real file's strings."""

    def __init__(self, printer, section):
        self._printer = printer
        self._section = {k.lower(): v for k, v in section.items()}

    def get_printer(self):
        return self._printer

    def get(self, name, default=None):
        return self._section.get(name.lower(), default)

    def getint(self, name, default=None, minval=None, maxval=None):
        v = self._section.get(name.lower())
        if v is None:
            return default
        iv = int(v)
        if minval is not None and iv < minval:
            raise ValueError(name)
        if maxval is not None and iv > maxval:
            raise ValueError(name)
        return iv

    def getfloat(self, name, default=None, above=None, minval=None,
                 maxval=None):
        v = self._section.get(name.lower())
        if v is None:
            return default
        fv = float(v)
        if above is not None and not fv > above:
            raise ValueError(name)
        if minval is not None and fv < minval:
            raise ValueError(name)
        if maxval is not None and fv > maxval:
            raise ValueError(name)
        return fv

    def getboolean(self, name, default=None):
        v = self._section.get(name.lower())
        if v is None:
            return default
        return v.strip().lower() in ("1", "true", "yes", "on")


# ---------------------------------------------------------------------------
# Loading the real modules
# ---------------------------------------------------------------------------
def load_fan_module(path):
    """Load the real stock fan.py with pulse_counter stubbed (only used
    for the tachometer FrequencyCounter)."""
    klippy = types.ModuleType("klippy")
    klippy.__path__ = []
    extras = types.ModuleType("klippy.extras")
    extras.__path__ = []
    pc = types.ModuleType("klippy.extras.pulse_counter")

    class FrequencyCounter:
        def __init__(self, printer, pin, sample_time, poll_time):
            pass

        def get_frequency(self):
            return 0.0

    pc.FrequencyCounter = FrequencyCounter
    sys.modules["klippy"] = klippy
    sys.modules["klippy.extras"] = extras
    sys.modules["klippy.extras.pulse_counter"] = pc
    extras.pulse_counter = pc
    spec = importlib.util.spec_from_file_location("klippy.extras.fan", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def load_purifier_module(path):
    """Load a (patched) purifier.py. It imports only stdlib."""
    spec = importlib.util.spec_from_file_location("purifier_patched", path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def parse_fan_section(cfg_path):
    cp = configparser.ConfigParser(interpolation=None, strict=False)
    cp.read(cfg_path)
    return dict(cp["fan"])


def build_cfg_tree(stock_cfg, patch_names, workdir):
    """Copy the stock printer.cfg, apply the named config patches in
    order with the repo's exact command, return the patched path."""
    cfg_dir = os.path.join(workdir, "config")
    os.makedirs(cfg_dir, exist_ok=True)
    cfg_path = os.path.join(cfg_dir, "printer.cfg")
    shutil.copyfile(stock_cfg, cfg_path)
    for name in patch_names:
        ok, out = apply_patch(os.path.join(PATCHES_DIR, name), cfg_dir)
        if not ok:
            raise SystemExit("patch failed: %s\n%s" % (name, out))
    proc = run(["python3", "-c",
                "import configparser; c=configparser.ConfigParser("
                "interpolation=None, strict=False); "
                "c.read(%r); dict(c['fan'])" % cfg_path])
    if proc.returncode != 0:
        raise SystemExit("patched printer.cfg does not parse: %s"
                         % proc.stderr)
    return cfg_path


# ---------------------------------------------------------------------------
# One scenario: build the real objects for a tree, replay the sequence.
# ---------------------------------------------------------------------------
class Scenario:
    def __init__(self, fan_mod, pur_mod, cfg_path, label):
        self.label = label
        self.reactor = FakeReactor()
        self.exhaust_fan = FakeFan()
        self.inner_fan = FakeFan()
        self.cavity_fan = FakeFan()
        self.power_enable_calls = []

        # The real Purifier, hand-built (__new__), with the [fan_generic]
        # fans wired through the real PurifierFanRouter exactly as
        # Purifier.__init__ wires them.
        self.pur = pur_mod.Purifier.__new__(pur_mod.Purifier)
        pur = self.pur
        pur.printer = None  # set below, once the generics exist
        pur.reactor = self.reactor
        pur._power_detected = True
        pur._exhaust_delay_timer = "exhaust_timer"
        pur._inner_delay_timer = "inner_timer"
        pur._work_time_monitor_timer = "work_timer"
        pur.last_print_time = 0.0
        pur.is_print_task_delay_turnoffing_exhaust = False
        pur.is_print_task_delay_turnoffing_inner = False
        pur.config_info = {"exhaust_delay_time": 180,
                           "inner_delay_time": 180,
                           "inner_work_time": 0.0}
        pur.purifier_mode = pur_mod.MODE_IDLE
        pur.desired_chamber_temp = 0
        pur.inner_fan_speed_threshold = 0.6
        pur.dynamic_fan_control_default = False
        pur.dynamic_fan_control = False
        pur.preheat_wait_enabled = False
        pur.fan_rpm_fault_counter = 0
        pur.fan_fault_reported = False
        pur.print_stats = None
        pur._inner_last_turn_on_time = None
        pur.config_path = "purifier.cfg"
        pur._set_power_enable = lambda pt: self.power_enable_calls.append(pt)

        exhaust_generic = FakeFanGeneric(self.exhaust_fan)
        inner_generic = FakeFanGeneric(self.inner_fan)
        cavity_generic = FakeFanGeneric(self.cavity_fan)
        exhaust_generic.fan = pur_mod.PurifierFanRouter(
            self.exhaust_fan, pur.set_exhaust_fan_speed,
            lambda: pur._power_detected)
        inner_generic.fan = pur_mod.PurifierFanRouter(
            self.inner_fan, pur.set_inner_fan_speed,
            lambda: pur._power_detected)
        pur._exhaust_fan = exhaust_generic
        pur._inner_fan = inner_generic

        generics = {"fan_generic exhaust_fan": exhaust_generic,
                    "fan_generic circulation_fan": inner_generic,
                    "fan_generic cavity_fan": cavity_generic}
        printer = FakePrinter(self.reactor, generics)
        pur.printer = printer
        self.printer = printer

        # The real PrinterFan, built from this tree's real [fan] section.
        fan_section = parse_fan_section(cfg_path)
        self.fan_section = fan_section
        self.printer_fan = fan_mod.PrinterFan(
            FakeConfig(printer, fan_section))

    def m106(self, params):
        gcmd = FakeGcmd(params)
        self.printer_fan.cmd_M106(gcmd)
        return gcmd

    def m107(self, params):
        gcmd = FakeGcmd(params)
        self.printer_fan.cmd_M107(gcmd)
        return gcmd

    def exhaust_timer_cancelled(self, since=0):
        """True if the exhaust delay-off timer was cancelled (set to
        NEVER) by a timer call at or after index ``since`` in the call
        log. The timer is also set to NEVER by set_exhaust_fan_speed(0)
        during the hot-chamber start, so a bare "is NEVER" check cannot
        tell a later M106 cancel apart -- callers snapshot the log
        length before the M106 step and pass it as ``since``."""
        return any(
            t == "exhaust_timer" and w is self.reactor.NEVER
            for t, w in self.reactor.timer_calls[since:])

    def exhaust_timer_armed(self):
        """True only if the exhaust timer is armed to a real future
        time (as opposed to NEVER or unset)."""
        when = self.reactor.timers.get("exhaust_timer")
        return when is not None and when is not self.reactor.NEVER

    def inner_timer_armed_at(self):
        return self.reactor.timers.get("inner_timer")


def run_scenario(fan_mod, pur_mod, cfg_path, label, expect_buggy):
    print("scenario: %s" % label)
    s = Scenario(fan_mod, pur_mod, cfg_path, label)
    pur = s.pur

    # [fan] contents, from the real patched file.
    if expect_buggy:
        check(label + ": [fan] still maps exhaust_fan_id 3 (bug present)",
              s.fan_section.get("exhaust_fan_id") == "3"
              and s.fan_section.get("exhaust_fan") == "exhaust_fan",
              "section=%r" % (s.fan_section,))
        check(label + ": extendable_fan has id 3",
              3 in s.printer_fan.extendable_fan,
              "ids=%r" % (sorted(s.printer_fan.extendable_fan),))
    else:
        check(label + ": [fan] has aux_cool_fan_id 2, no exhaust mapping",
              s.fan_section.get("aux_cool_fan_id") == "2"
              and "exhaust_fan" not in s.fan_section
              and "exhaust_fan_id" not in s.fan_section,
              "section=%r" % (s.fan_section,))
        check(label + ": extendable_fan has only id 2",
              sorted(s.printer_fan.extendable_fan) == [2],
              "ids=%r" % (sorted(s.printer_fan.extendable_fan),))
        check(label + ": exhaust_fan_id stays None",
              s.printer_fan.exhaust_fan_id is None,
              "got %r" % (s.printer_fan.exhaust_fan_id,))

    # 1. Start G-code (reporter's line 294):
    #    SET_PURIFIER_MODE MODE=3 DESIRE_TEMP=45 FAN_SPEED=0.6 DELAY_OFF=600
    pur._setup_hot_chamber_mode(
        FakeGcmd({"DESIRE_TEMP": 45.0, "FAN_SPEED": 0.6, "DELAY_OFF": 600}))
    check(label + ": hot-chamber start: inner fan on at 0.6",
          s.inner_fan.last_fan_value == 0.6,
          "got %r" % (s.inner_fan.last_fan_value,))
    check(label + ": hot-chamber start: exhaust fan off",
          s.exhaust_fan.last_fan_value == 0.0,
          "got %r" % (s.exhaust_fan.last_fan_value,))
    check(label + ": hot-chamber start: exhaust delay 0, inner delay 600",
          pur.config_info["exhaust_delay_time"] == 0
          and pur.config_info["inner_delay_time"] == 600,
          "config_info=%r" % (pur.config_info,))
    # Hot-chamber periodic check turns the exhaust off if running.
    pur._handle_hot_chamber_mode(s.reactor.monotonic())
    check(label + ": hot-chamber check: exhaust still off",
          s.exhaust_fan.last_fan_value == 0.0)

    # 2. PRINT_END -> SET_PURIFIER_MODE MODE=0 (fluidd.cfg:273, IDLE).
    pur._setup_idle_mode(FakeGcmd({}))
    check(label + ": PRINT_END: mode is IDLE",
          pur.purifier_mode == pur_mod.MODE_IDLE,
          "got %r" % (pur.purifier_mode,))
    check(label + ": PRINT_END: circulation delay-off armed at +600 s",
          s.inner_timer_armed_at() == s.reactor.monotonic() + 600,
          "timers=%r" % (s.reactor.timers,))
    check(label + ": PRINT_END: exhaust delay-off not armed (fan off)",
          not s.exhaust_timer_armed(),
          "timers=%r" % (s.reactor.timers,))

    # 3. The slicer's trailing M106 P3 S178 (reporter's line 55238).
    # Snapshot the timer log first: set_exhaust_fan_speed(0) during the
    # hot-chamber start already set the exhaust timer to NEVER once, so
    # only a NEW cancel during this M106 counts as the bug.
    calls_before_m106 = len(s.reactor.timer_calls)
    gcmd = s.m106({"S": 178, "P": 3})
    if expect_buggy:
        check(label + ": M106 P3 S178 drives exhaust to 178/255",
              abs(s.exhaust_fan.last_fan_value - 178 / 255.0) < 1e-9,
              "got %r" % (s.exhaust_fan.last_fan_value,))
        check(label + ": M106 P3 S178 cancels the exhaust delay-off timer",
              s.exhaust_timer_cancelled(since=calls_before_m106),
              "timer_calls=%r" % (s.reactor.timer_calls,))
        check(label + ": M106 P3: circulation delay-off still armed",
              s.inner_timer_armed_at() == s.reactor.monotonic() + 600,
              "timers=%r" % (s.reactor.timers,))
    else:
        check(label + ": M106 P3 answers 'Unsupported fan ID: 3'",
              any("Unsupported fan ID: 3" in r for r in gcmd.responses),
              "responses=%r" % (gcmd.responses,))
        check(label + ": M106 P3 leaves the exhaust fan off",
              s.exhaust_fan.last_fan_value == 0.0,
              "got %r" % (s.exhaust_fan.last_fan_value,))
        check(label + ": M106 P3 does not cancel any exhaust timer",
              not s.exhaust_timer_cancelled(since=calls_before_m106),
              "timer_calls=%r" % (s.reactor.timer_calls,))
        check(label + ": M106 P3: circulation delay-off still armed",
              s.inner_timer_armed_at() == s.reactor.monotonic() + 600,
              "timers=%r" % (s.reactor.timers,))

    # 4. M106 P2 (cavity/aux fan) is untouched on both trees.
    s.m106({"S": 128, "P": 2})
    check(label + ": M106 P2 still drives the cavity fan to 128/255",
          abs(s.cavity_fan.last_fan_value - 128 / 255.0) < 1e-9,
          "got %r" % (s.cavity_fan.last_fan_value,))

    if not expect_buggy:
        # 5. Manual control survives the mapping removal:
        #    SET_FAN_SPEED FAN=exhaust_fan goes through the router.
        s.pur._exhaust_fan.fan.set_speed_from_command(0.5)
        check(label + ": SET_FAN_SPEED FAN=exhaust_fan still sets it",
              s.exhaust_fan.last_fan_value == 0.5,
              "got %r" % (s.exhaust_fan.last_fan_value,))
        # 6. M107 P3 is likewise ignored again, exactly as on stock.
        gcmd = s.m107({"P": 3})
        check(label + ": M107 P3 answers 'Unsupported fan ID: 3'",
              any("Unsupported fan ID: 3" in r for r in gcmd.responses),
              "responses=%r" % (gcmd.responses,))


def main(argv):
    stock_root = DEFAULT_STOCK
    if "--stock" in argv:
        stock_root = argv[argv.index("--stock") + 1]
    stock_cfg = os.path.join(
        stock_root, "rootfs.original", "home", "lava",
        "origin_printer_data", "config", "printer.cfg")
    stock_fan = os.path.join(
        stock_root, "rootfs.original", "home", "lava", "klipper",
        "klippy", "extras", "fan.py")
    stock_purifier = os.path.join(
        stock_root, "rootfs.original", "home", "lava", "klipper",
        "klippy", "extras", "purifier.py")
    for path in (stock_cfg, stock_fan, stock_purifier):
        if not os.path.isfile(path):
            print("missing stock file: %s\n"
                  "pass --stock <extraction dir holding rootfs.original>"
                  % path)
            return 2

    tmp = tempfile.mkdtemp(prefix="exhaust706-")
    try:
        # The two printer.cfg trees (exact patch command, filename order).
        buggy_cfg = build_cfg_tree(
            stock_cfg, ["01-purifier-fan-generic.patch"],
            os.path.join(tmp, "buggy"))
        fixed_cfg = build_cfg_tree(
            stock_cfg, ["01-purifier-fan-generic.patch",
                        "02-remove-exhaust-fan-m106-mapping.patch"],
            os.path.join(tmp, "fixed"))
        # The real overlay-41-patched purifier.py (exact patch command).
        pur_dir = os.path.join(tmp, "klippy", "extras")
        os.makedirs(pur_dir, exist_ok=True)
        pur_path = os.path.join(pur_dir, "purifier.py")
        shutil.copyfile(stock_purifier, pur_path)
        ok, out = apply_patch(
            os.path.join(KLIPPER_PATCHES_DIR,
                         "01-purifier-fan-generic.patch"),
            tmp)  # -d is the tree root: the patch path is
        # a/klippy/extras/purifier.py, -p1 strips "a/"
        if not ok:
            raise SystemExit("klipper patch 01 failed:\n%s" % out)
        proc = run(["python3", "-m", "py_compile", pur_path])
        if proc.returncode != 0:
            raise SystemExit("py_compile failed on patched purifier.py:\n%s"
                             % proc.stderr)

        fan_mod = load_fan_module(stock_fan)
        pur_mod = load_purifier_module(pur_path)

        run_scenario(fan_mod, pur_mod, buggy_cfg,
                     "unpatched (01 only)", expect_buggy=True)
        run_scenario(fan_mod, pur_mod, fixed_cfg,
                     "patched (01+02)", expect_buggy=False)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print("\n%d checks passed, %d failed"
          % (PASSES[0], len(FAILURES)))
    if FAILURES:
        print("FAILED:")
        for label in FAILURES:
            print("  - %s" % label)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
