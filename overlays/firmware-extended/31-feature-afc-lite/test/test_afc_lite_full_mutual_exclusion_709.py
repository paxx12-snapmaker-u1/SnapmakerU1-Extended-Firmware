#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
"""Behavioural harness for #709 (AFC Lite + full AFC add-on both enabled
halts Klipper with "Option 'enabled' is not valid in section 'afc'").

Stdlib only. No live printer, no flashing, no root needed. It extracts
the ``enabled`` (and ``disabled``) ``cmd`` blocks from the two
firmware-config yaml files, rewrites their absolute printer paths into
a fake root, and runs them with ``bash -xc`` exactly as firmware-config
does, against stubbed installer / Klipper-restart commands.

    python3 test_afc_lite_full_mutual_exclusion_709.py [--expect-buggy]
        [--full-yaml PATH] [--lite-yaml PATH]

The yaml paths default to the two files in this repo (located from the
test file's own path). Pass explicit paths to run against unpatched
copies for the negative control.

Cases (default mode, patched yaml):
  A  full-AFC enable, lite symlink present  -> symlink removed, installer -e runs
  B  full-AFC enable, no lite symlink       -> installer -e runs
  C  lite enable, full-AFC marker present + symlink present -> exit 1, symlink untouched, no restart
  D  lite enable, no marker, no symlink    -> symlink created, Klipper restarts
  E  lite enable, marker present, no symlink -> exit 1, no symlink created, no restart
  F  disable paths still work (lite disable removes symlink + restarts;
     full disable runs installer -d)

Negative control (proves the harness catches the bug):
  --expect-buggy against the CURRENT (unpatched) yaml inverts the
  expectations for A and C to the buggy behaviour (full enable leaves
  the symlink in place; lite enable with the marker present succeeds).
  Unpatched yaml must PASS in that mode and FAIL the mutual-exclusion
  checks (A, C, E) in default mode; patched yaml must PASS in default
  mode.

Notes:
  * The harness does not parse YAML with a library (stdlib only); it
    extracts the literal ``- |`` block under each option's ``cmd`` and
    asserts the anchors it needs, so a yaml restructure fails loudly
    instead of silently testing the wrong script. Full YAML validation
    (PyYAML) was done separately during Pass 1.
  * ``test -e`` in the full-AFC guard (not ``-f``) is deliberate: it
    removes the lite config whether it is a symlink or a real file.
    The lite guard's ``test -f`` on AFC_utils.py is the same marker
    test the full-AFC toggle's own get_cmd uses, so the two toggles
    agree on what "full AFC enabled" means.
"""

import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_ROOT = HERE
for _ in range(4):
    REPO_ROOT = os.path.dirname(REPO_ROOT)

DEFAULT_FULL_YAML = os.path.join(
    REPO_ROOT, "overlays/mods/afc/03-AFC-Klipper-Add-On/root/usr/local/"
    "share/firmware-config/functions/26_enable_afc.yaml")
DEFAULT_LITE_YAML = os.path.join(
    REPO_ROOT, "overlays/firmware-extended/31-feature-afc-lite/root/usr/"
    "local/share/firmware-config/functions/23_settings_afc.yaml")

LITE_LINK = "/oem/printer_data/config/extended/klipper/afc.cfg"
LITE_TARGET = "/usr/local/share/firmware-config/tweaks/klipper/afc.cfg"
FULL_MARKER = "/home/lava/klipper/klippy/extras/AFC_utils.py"
INSTALLER = "/home/lava/AFC-Klipper-Add-On/include/U1_extended_firmware_install.sh"
KLIPPER_INIT = "/etc/init.d/S60klipper"

# Absolute printer paths the scripts may use, mapped to their place in
# the fake root. Anything else absolute in a script fails the run.
PATHS = {
    LITE_LINK: "oem/printer_data/config/extended/klipper/afc.cfg",
    LITE_TARGET: "usr/local/share/firmware-config/tweaks/klipper/afc.cfg",
    FULL_MARKER: "home/lava/klipper/klippy/extras/AFC_utils.py",
    INSTALLER: "home/lava/AFC-Klipper-Add-On/include/U1_extended_firmware_install.sh",
    KLIPPER_INIT: "etc/init.d/S60klipper",
}

RESULTS = []


def check(label, cond, detail=""):
    RESULTS.append((label, bool(cond), detail))
    print(f"  {'PASS' if cond else 'FAIL'}  {label}" + (f"  ({detail})" if detail and not cond else ""))


def extract_cmd(yaml_path, option):
    """Return the ``enabled``/``disabled`` cmd script from a yaml file.

    Finds the option block, then its ``cmd:`` list (``- bash``, ``- -xc``,
    ``- |`` + literal block), and returns the dedented block text.
    """
    with open(yaml_path) as f:
        lines = f.read().splitlines()
    opt_idx = None
    opt_indent = None
    for i, ln in enumerate(lines):
        m = re.fullmatch(r'(\s*)' + re.escape(option) + r':\s*', ln)
        if m:
            opt_idx, opt_indent = i, len(m.group(1))
            break
    assert opt_idx is not None, f"{yaml_path}: option {option!r} not found"
    cmd_idx = None
    for i in range(opt_idx + 1, len(lines)):
        ln = lines[i]
        if not ln.strip():
            continue
        if len(ln) - len(ln.lstrip()) <= opt_indent:
            break
        if re.fullmatch(r'\s*cmd:\s*', ln):
            cmd_idx = i
            break
    assert cmd_idx is not None, f"{yaml_path}: no cmd: under {option!r}"
    items = []
    i = cmd_idx + 1
    while i < len(lines) and re.match(r'\s*- ', lines[i]):
        items.append(lines[i])
        i += 1
    assert len(items) == 3, f"{yaml_path}: {option} cmd is not [bash, -xc, block]: {items!r}"
    assert items[0].strip() == "- bash" and items[1].strip() == "- -xc", \
        f"{yaml_path}: {option} cmd does not start [bash, -xc]: {items!r}"
    assert items[2].strip() == "- |", \
        f"{yaml_path}: {option} cmd has no literal block: {items[2]!r}"
    bar_indent = len(items[2]) - len(items[2].lstrip())
    block = []
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            block.append("")
            i += 1
            continue
        if len(ln) - len(ln.lstrip()) <= bar_indent:
            break
        block.append(ln)
        i += 1
    while block and block[-1] == "":
        block.pop()
    first = next(b for b in block if b.strip())
    dedent = len(first) - len(first.lstrip())
    return "\n".join(b[dedent:] if b.strip() else "" for b in block) + "\n"


def build_fake_root():
    root = tempfile.mkdtemp(prefix="afc709-")
    target = os.path.join(root, PATHS[LITE_TARGET])
    os.makedirs(os.path.dirname(target), exist_ok=True)
    with open(target, "w") as f:
        f.write("# fake afc.cfg (harness target)\n[AFC]\nenabled: True\n")
    inst = os.path.join(root, PATHS[INSTALLER])
    os.makedirs(os.path.dirname(inst), exist_ok=True)
    with open(inst, "w") as f:
        f.write('#!/bin/sh\necho "installer $*" >> "'
                + os.path.join(root, "invocations.log") + '"\n')
    os.chmod(inst, 0o755)
    klip = os.path.join(root, PATHS[KLIPPER_INIT])
    os.makedirs(os.path.dirname(klip), exist_ok=True)
    with open(klip, "w") as f:
        f.write('#!/bin/sh\necho "klipper $*" >> "'
                + os.path.join(root, "invocations.log") + '"\n')
    os.chmod(klip, 0o755)
    os.makedirs(os.path.join(root, "oem/printer_data/config/extended/klipper"),
                exist_ok=True)
    os.makedirs(os.path.join(root, "home/lava/klipper/klippy/extras"),
                exist_ok=True)
    return root


def rewrite(script, root):
    out = script
    for real in sorted(PATHS, key=len, reverse=True):
        out = out.replace(real, os.path.join(root, PATHS[real]))
    # Every absolute path left in the script must live under the fake
    # root (the replaced paths appear as substrings of the rewritten
    # ones, so a plain substring check would false-positive).
    for m in re.finditer(r'(?<![\w/])/(?:[A-Za-z0-9._-]+/)*[A-Za-z0-9._-]+', out):
        assert m.group(0).startswith(root + "/"), \
            f"absolute path outside the fake root: {m.group(0)!r}\n{out}"
    return out


def run_script(script, root):
    proc = subprocess.run(["bash", "-xc", rewrite(script, root)],
                          capture_output=True, text=True)
    log = os.path.join(root, "invocations.log")
    inv = open(log).read() if os.path.exists(log) else ""
    return proc.returncode, proc.stdout, proc.stderr, inv


def fake_paths(root):
    return {
        "link": os.path.join(root, PATHS[LITE_LINK]),
        "target": os.path.join(root, PATHS[LITE_TARGET]),
        "marker": os.path.join(root, PATHS[FULL_MARKER]),
    }


def set_symlink(p):
    if os.path.lexists(p["link"]):
        os.remove(p["link"])
    os.symlink(p["target"], p["link"])


def set_marker(p):
    with open(p["marker"], "w") as f:
        f.write("# fake AFC_utils.py (full AFC active)\n")


def link_intact(p):
    return (os.path.islink(p["link"])
            and os.readlink(p["link"]) == p["target"])


def main(argv):
    expect_buggy = "--expect-buggy" in argv
    full_yaml, lite_yaml = DEFAULT_FULL_YAML, DEFAULT_LITE_YAML
    for i, a in enumerate(argv):
        if a == "--full-yaml":
            full_yaml = argv[i + 1]
        if a == "--lite-yaml":
            lite_yaml = argv[i + 1]
    full_enable = extract_cmd(full_yaml, "enabled")
    full_disable = extract_cmd(full_yaml, "disabled")
    lite_enable = extract_cmd(lite_yaml, "enabled")
    lite_disable = extract_cmd(lite_yaml, "disabled")
    assert "U1_extended_firmware_install.sh -e" in full_enable
    assert "S60klipper restart" in lite_enable
    print(f"full yaml: {full_yaml}\nlite yaml: {lite_yaml}")
    print(f"mode: {'NEGATIVE CONTROL (expect buggy)' if expect_buggy else 'patched'}")

    def case(name, script, setup):
        root = build_fake_root()
        p = fake_paths(root)
        setup(p)
        rc, _out, _err, inv = run_script(script, root)
        return root, p, rc, inv

    # --- A: full-AFC enable with the lite symlink present ---
    root, p, rc, inv = case("A", full_enable,
                            lambda p: set_symlink(p))
    if expect_buggy:
        check("A full enable leaves the lite symlink in place (bug)",
              os.path.lexists(p["link"]), "symlink was removed")
        check("A full enable still runs the installer",
              "installer -e" in inv, f"invocations: {inv!r}")
        check("A full enable exits 0", rc == 0, f"rc={rc}")
    else:
        check("A full enable removes the lite symlink",
              not os.path.lexists(p["link"]), "symlink still present")
        check("A full enable still runs the installer",
              "installer -e" in inv, f"invocations: {inv!r}")
        check("A full enable exits 0", rc == 0, f"rc={rc}")
    shutil.rmtree(root, ignore_errors=True)

    # --- B: full-AFC enable, no lite symlink ---
    if not expect_buggy:
        root, p, rc, inv = case("B", full_enable, lambda p: None)
        check("B full enable with no symlink exits 0", rc == 0, f"rc={rc}")
        check("B full enable runs the installer",
              "installer -e" in inv, f"invocations: {inv!r}")
        shutil.rmtree(root, ignore_errors=True)

    # --- C: lite enable with the full-AFC marker present ---
    def setup_c(p):
        set_symlink(p)
        set_marker(p)
    root, p, rc, inv = case("C", lite_enable, setup_c)
    if expect_buggy:
        check("C lite enable with full AFC active succeeds (bug)",
              rc == 0, f"rc={rc}")
        check("C lite enable leaves the symlink in place (bug)",
              link_intact(p), "symlink missing or retargeted")
        check("C lite enable restarts Klipper (bug)",
              "klipper restart" in inv, f"invocations: {inv!r}")
    else:
        check("C lite enable with full AFC active exits 1",
              rc == 1, f"rc={rc}")
        check("C lite enable leaves the symlink untouched",
              link_intact(p), "symlink missing or retargeted")
        check("C lite enable does not restart Klipper",
              "klipper restart" not in inv, f"invocations: {inv!r}")
    shutil.rmtree(root, ignore_errors=True)

    if not expect_buggy:
        # --- D: lite enable, no marker, no symlink ---
        root, p, rc, inv = case("D", lite_enable, lambda p: None)
        check("D lite enable with no marker exits 0", rc == 0, f"rc={rc}")
        check("D lite enable creates the symlink",
              link_intact(p), "symlink missing or wrong target")
        check("D lite enable restarts Klipper",
              "klipper restart" in inv, f"invocations: {inv!r}")
        shutil.rmtree(root, ignore_errors=True)

        # --- E: lite enable, marker present, no symlink ---
        root, p, rc, inv = case("E", lite_enable,
                                lambda p: set_marker(p))
        check("E lite enable with marker and no symlink exits 1",
              rc == 1, f"rc={rc}")
        check("E lite enable creates no symlink",
              not os.path.lexists(p["link"]), "symlink was created")
        check("E lite enable does not restart Klipper",
              "klipper restart" not in inv, f"invocations: {inv!r}")
        shutil.rmtree(root, ignore_errors=True)

        # --- F: disable paths still work ---
        root, p, rc, inv = case("F-lite", lite_disable,
                                lambda p: set_symlink(p))
        check("F lite disable removes the symlink",
              not os.path.lexists(p["link"]), "symlink still present")
        check("F lite disable restarts Klipper",
              "klipper restart" in inv, f"invocations: {inv!r}")
        check("F lite disable exits 0", rc == 0, f"rc={rc}")
        shutil.rmtree(root, ignore_errors=True)

        root, p, rc, inv = case("F-full", full_disable, lambda p: None)
        check("F full disable runs the installer with -d",
              "installer -d" in inv, f"invocations: {inv!r}")
        check("F full disable exits 0", rc == 0, f"rc={rc}")
        shutil.rmtree(root, ignore_errors=True)

    failed = [r for r in RESULTS if not r[1]]
    print(f"\n{len(RESULTS) - len(failed)}/{len(RESULTS)} checks passed")
    if failed:
        print("FAILED:")
        for label, _ok, detail in failed:
            print(f"  - {label}: {detail}")
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
