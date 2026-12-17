#!/usr/bin/env python3
"""Behavioural harness for the sudo shim (issue #783).

Loads the real `sudo-shim.c` from the overlay, compiles it natively, and
drives it through the invocations that matter — no printer needed.

Positive cases: the exact commands Moonraker's stock fork issues
(`machine.py`, BaseProvider, provider = none — `exec_sudo_command`
runs `sudo <command>`):
  sudo systemctl reboot    (reboot)
  sudo systemctl poweroff  (shutdown, default shutdown_action)
  sudo systemctl halt      (shutdown with shutdown_action: halt)
plus the bare forms upstream Moonraker falls back to when systemctl is
absent, and the `sudo -S …` form used when a sudo password is configured.
Each must exit 0 and invoke exactly the expected power target, with no
extra arguments.

Negative cases: everything else must exit non-zero and invoke NO target
at all — in particular `systemctl restart …` (service actions are 503
with provider = none), `systemctl --version` / `ls /root` (only used by
Moonraker's sudo-info probe), shells, and flag/extra-argument smuggling.

The power targets are fake recorder scripts (compile-time overrides
SUDO_SHIM_REBOOT / SUDO_SHIM_POWEROFF / SUDO_SHIM_HALT), so no case can
reboot the machine running the harness.

Modes:
  patched (default): run all cases against the compiled shim.
  stock: negative control — run the exact Moonraker invocations with a
    PATH that contains no sudo and confirm they fail with
    FileNotFoundError, reproducing the reported moonraker.log failure
    ("Command (sudo systemctl reboot) failed … No such file or
    directory: 'sudo'"). This proves the harness catches the bug.
    Optional --rootfs <dir> additionally asserts that a stock rootfs
    extract has no /usr/bin/sudo (the bug precondition).

Usage:
  python3 sudo_shim_test.py [--mode patched|stock] [--rootfs DIR] [--cc CC]
  Exit code 0 means every case behaved as expected for that mode.
"""

import argparse
import os
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.join(HERE, "..", "src", "sudo-shim.c")

# (argv after "sudo", expected fake target name or None for rejection)
POSITIVE_CASES = [
    (["systemctl", "reboot"], "reboot"),
    (["systemctl", "poweroff"], "poweroff"),
    (["systemctl", "halt"], "halt"),
    (["reboot"], "reboot"),
    (["poweroff"], "poweroff"),
    (["halt"], "halt"),
    (["-S", "systemctl", "reboot"], "reboot"),
    (["-S", "systemctl", "poweroff"], "poweroff"),
    (["-S", "reboot"], "reboot"),
]

NEGATIVE_CASES = [
    [],
    ["systemctl"],
    ["systemctl", "restart", "moonraker"],
    ["systemctl", "restart", "klipper"],
    ["systemctl", "status", "moonraker"],
    ["systemctl", "show", "moonraker"],
    ["systemctl", "--version"],
    ["systemctl", "daemon-reload"],
    ["ls", "/root"],
    ["sh"],
    ["bash"],
    ["systemctl", "reboot", "--force"],
    ["systemctl", "reboot", "extra"],
    ["systemctl", "poweroff", "extra"],
    ["reboot", "-f"],
    ["reboot", "extra"],
    ["-S", "sh"],
    ["-S"],
    ["-S", "systemctl", "restart", "moonraker"],
    ["SYSTEMCTL", "reboot"],
    ["--help"],
    ["-n", "systemctl", "reboot"],
    ["systemctl", "reboot", "--", "x"],
]

# Exact Moonraker invocations from the reported moonraker.log.
STOCK_COMMANDS = [
    ["sudo", "systemctl", "reboot"],
    ["sudo", "systemctl", "poweroff"],
]


def build_shim(tmpdir, cc):
    """Compile sudo-shim.c natively with fake power targets."""
    fakes = {}
    for name in ("reboot", "poweroff", "halt"):
        path = os.path.join(tmpdir, "fake-" + name)
        with open(path, "w") as f:
            f.write("#!/bin/sh\n")
            f.write('echo "$0 $*" >> "$FAKE_LOG"\n')
        os.chmod(path, 0o755)
        fakes[name] = path
    shim = os.path.join(tmpdir, "sudo-shim")
    cmd = [
        cc, "-O2", "-Wall", "-Wextra", "-Werror",
        '-DSUDO_SHIM_REBOOT="' + fakes["reboot"] + '"',
        '-DSUDO_SHIM_POWEROFF="' + fakes["poweroff"] + '"',
        '-DSUDO_SHIM_HALT="' + fakes["halt"] + '"',
        "-o", shim, SRC,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        print("COMPILE FAILED:\n" + proc.stderr)
        sys.exit(2)
    return shim, os.path.join(tmpdir, "fake.log")


def run_case(shim, argv, log_path, env):
    """Run one shim invocation; return (exit code, log contents)."""
    if os.path.exists(log_path):
        os.unlink(log_path)
    env = dict(env)
    env["FAKE_LOG"] = log_path
    proc = subprocess.run([shim] + argv, capture_output=True,
                          text=True, env=env)
    invoked = ""
    if os.path.exists(log_path):
        with open(log_path) as f:
            invoked = f.read().strip()
    return proc.returncode, invoked, proc.stderr.strip()


def mode_patched(cc):
    passed = failed = 0
    with tempfile.TemporaryDirectory() as tmpdir:
        shim, log_path = build_shim(tmpdir, cc)
        env = dict(os.environ)
        for argv, expected in POSITIVE_CASES:
            rc, invoked, _ = run_case(shim, argv, log_path, env)
            want = os.path.join(tmpdir, "fake-" + expected)
            if rc == 0 and invoked == want:
                passed += 1
            else:
                failed += 1
                print(f"FAIL positive {argv}: rc={rc} invoked={invoked!r} "
                      f"(want rc=0, {want!r})")
        for argv in NEGATIVE_CASES:
            rc, invoked, _ = run_case(shim, argv, log_path, env)
            if rc != 0 and invoked == "":
                passed += 1
            else:
                failed += 1
                print(f"FAIL negative {argv}: rc={rc} invoked={invoked!r} "
                      f"(want rc!=0, no invocation)")
    print(f"patched mode: {passed} passed, {failed} failed")
    return 1 if failed else 0


def mode_stock(rootfs):
    passed = failed = 0
    with tempfile.TemporaryDirectory() as emptydir:
        env = {"PATH": emptydir}
        for cmd in STOCK_COMMANDS:
            try:
                subprocess.run(cmd, capture_output=True, env=env,
                               check=True)
            except FileNotFoundError as e:
                passed += 1
                print(f"OK stock: {' '.join(cmd)} -> FileNotFoundError "
                      f"({e.strerror}: {e.filename!r})")
            except subprocess.CalledProcessError:
                failed += 1
                print(f"FAIL stock: {' '.join(cmd)} ran instead of "
                      f"failing to exec")
            else:
                failed += 1
                print(f"FAIL stock: {' '.join(cmd)} unexpectedly succeeded")
    if rootfs is not None:
        sudo_path = os.path.join(rootfs, "usr", "bin", "sudo")
        if not os.path.exists(sudo_path):
            passed += 1
            print(f"OK stock rootfs {rootfs}: no /usr/bin/sudo")
        else:
            failed += 1
            print(f"FAIL stock rootfs {rootfs}: /usr/bin/sudo exists")
        systemctl_path = os.path.join(rootfs, "usr", "bin", "systemctl")
        if not os.path.exists(systemctl_path):
            passed += 1
            print(f"OK stock rootfs {rootfs}: no /usr/bin/systemctl")
        else:
            failed += 1
            print(f"FAIL stock rootfs {rootfs}: /usr/bin/systemctl exists")
    print(f"stock mode: {passed} passed, {failed} failed")
    return 1 if failed else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mode", choices=["patched", "stock"],
                        default="patched")
    parser.add_argument("--rootfs", default=None,
                        help="stock rootfs extract (stock mode only)")
    parser.add_argument("--cc", default=os.environ.get("CC", "cc"),
                        help="C compiler for the native build")
    args = parser.parse_args()
    if not os.path.exists(SRC):
        print(f"missing source: {SRC}")
        return 2
    if args.mode == "patched":
        return mode_patched(args.cc)
    return mode_stock(args.rootfs)


if __name__ == "__main__":
    sys.exit(main())
