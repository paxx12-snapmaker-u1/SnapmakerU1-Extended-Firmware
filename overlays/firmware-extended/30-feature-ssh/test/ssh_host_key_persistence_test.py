#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Behavioural test for the persistent SSH host key (issue #631).

Applies the 30-feature-ssh patches (01 then 02) to a stock S50dropbear
with the same flags create_firmware.sh uses, then boots the resulting
script twice inside a bwrap sandbox that stands in for the printer:

* /etc/dropbear is a symlink to /var/run/dropbear (tmpfs), exactly as in
  the firmware image, so a key generated there is gone on the next boot.
* /home/lava/printer_data is the persistent directory, kept across boots.
* The stub dropbear models dropbear 2022.83 (the version in the image):
  -r files are loaded at startup; a missing -r file is NOT created by
  -R (svr_ensure_hostkey only ever generates the default key files, at
  first connection). The stub therefore records the key a client would
  actually be served after one connection.

    ssh_host_key_persistence_test.py [--stock PATH]

The stock S50dropbear comes from `make extract`
(tmp/extracted-2.1.2/rootfs.original/etc/init.d/S50dropbear), or pass
--stock. The behavioural (bwrap) part is skipped with a clear message
when bwrap is not available; the patch-application part always runs.
Stdlib only.
"""

import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile

OVERLAY_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
REPO_DIR = os.path.dirname(os.path.dirname(os.path.dirname(OVERLAY_DIR)))
PATCH_01_COMMON = os.path.join(
    REPO_DIR, "overlays/common/02-enable-ssh/patches/01-enable-ssh.patch")
PATCH_01 = os.path.join(OVERLAY_DIR, "patches/01-check-ssh-config.patch")
PATCH_02 = os.path.join(OVERLAY_DIR, "patches/02-persist-ssh-host-key.patch")
DEFAULT_STOCK = os.path.join(
    REPO_DIR, "tmp/extracted-2.1.2/rootfs.original/etc/init.d/S50dropbear")

PERSISTENT_KEY = "/home/lava/printer_data/dropbear/dropbear_ed25519_host_key"
LEGACY_EXPOSED_KEY = ("/home/lava/printer_data/config/extended/"
                      "dropbear_ed25519_host_key")
DEFAULT_KEY = "/etc/dropbear/dropbear_ed25519_host_key"

_passes = 0
_failures = []


def check(name, cond, detail=""):
    global _passes
    if cond:
        _passes += 1
        print("  ok: %s" % name)
    else:
        _failures.append(name)
        print("  FAIL: %s %s" % (name, detail))


def run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, **kw)


def apply_patch(patchfile, workdir):
    """Apply one patch with the exact flags create_firmware.sh uses."""
    with open(patchfile, "rb") as fh:
        patch_bytes = fh.read()
    proc = subprocess.run(["patch", "-F", "0", "--no-backup-if-mismatch",
                           "-d", workdir, "-p1"],
                          input=patch_bytes, capture_output=True)
    return proc.returncode == 0


def build_script(stock, patches, workdir):
    """Apply patches in build order to a stock S50dropbear, return path."""
    os.makedirs(os.path.join(workdir, "etc/init.d"), exist_ok=True)
    script = os.path.join(workdir, "etc/init.d/S50dropbear")
    shutil.copyfile(stock, script)
    for patch in patches:
        if not apply_patch(patch, workdir):
            raise SystemExit("patch failed: %s" % patch)
    proc = run(["sh", "-n", script])
    if proc.returncode != 0:
        raise SystemExit("sh -n failed for %s:\n%s" % (script, proc.stderr))
    os.chmod(script, 0o755)
    return script


DROPBEAR_STUB = '''#!/usr/bin/env python3
"""Stub for /usr/sbin/dropbear, modelling dropbear 2022.83 host-key rules.

A -r file is loaded at startup if it exists. A missing -r file is NOT
created (with -R, svr_ensure_hostkey only generates the default key
files, at first connection). This stub models startup plus one client
connection and records the key that client would be served.
"""
import hashlib, json, os, sys

state_dir = os.environ["STUB_STATE"]
args = sys.argv[1:]
rfile = None
i = 0
while i < len(args):
    if args[i] == "-r" and i + 1 < len(args):
        rfile = args[i + 1]
        i += 2
    else:
        i += 1

def fingerprint(path):
    with open(path, "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()

def generate_default():
    path = "/etc/dropbear/dropbear_ed25519_host_key"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    with os.fdopen(fd, "wb") as fh:
        fh.write(os.urandom(32))
    return path

if rfile and os.path.exists(rfile):
    served = rfile
else:
    served = generate_default()

with open(os.path.join(state_dir, "dropbear.json"), "a") as fh:
    fh.write(json.dumps({"argv": args, "rfile": rfile,
                         "served": served,
                         "fingerprint": fingerprint(served)}) + "\\n")
sys.exit(0)
'''

DROPBEARKEY_STUB = '''#!/usr/bin/env python3
"""Stub for /usr/bin/dropbearkey: dropbearkey -t ed25519 -f <file>.

Writes 32 random bytes with mode 0600 (dropbearkey opens the file with
O_CREAT|O_EXCL, S_IRUSR|S_IWUSR) and refuses if the file already exists.
"""
import json, os, sys

state_dir = os.environ["STUB_STATE"]
args = sys.argv[1:]
outfile = args[args.index("-f") + 1]
fd = os.open(outfile, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
with os.fdopen(fd, "wb") as fh:
    fh.write(os.urandom(32))
with open(os.path.join(state_dir, "dropbearkey.json"), "a") as fh:
    fh.write(json.dumps({"argv": args}) + "\\n")
sys.exit(0)
'''

START_STOP_DAEMON_STUB = '''#!/usr/bin/env python3
"""Stub for start-stop-daemon: run the --exec target synchronously."""
import json, os, subprocess, sys

state_dir = os.environ["STUB_STATE"]
args = sys.argv[1:]
with open(os.path.join(state_dir, "ssd.json"), "a") as fh:
    fh.write(json.dumps({"argv": args}) + "\\n")
if "-S" not in args:
    sys.exit(0)  # stop: nothing running in the sandbox
prog = args[args.index("--exec") + 1]
rest = args[args.index("--") + 1:] if "--" in args else []
sys.exit(subprocess.run([prog] + rest).returncode)
'''

EXTENDED_CONFIG_STUB = '''#!/usr/bin/env python3
"""Stub for /usr/local/bin/extended-config.py: SSH is enabled."""
print("true")
'''

LOGGER_STUB = '#!/bin/sh\nexit 0\n'


class Sandbox:
    """A fake printer root, booted with bwrap."""

    def __init__(self, script):
        self.base = tempfile.mkdtemp(prefix="ssh-key-test-")
        self.state = os.path.join(self.base, "state")
        os.makedirs(self.state)
        root = os.path.join(self.base, "root")
        etc = os.path.join(root, "etc")
        os.makedirs(os.path.join(etc, "init.d"))
        os.makedirs(os.path.join(etc, "default"))
        os.symlink("/var/run/dropbear", os.path.join(etc, "dropbear"))
        shutil.copyfile(script, os.path.join(etc, "init.d/S50dropbear"))
        os.chmod(os.path.join(etc, "init.d/S50dropbear"), 0o755)
        os.makedirs(os.path.join(root, "home"))
        os.makedirs(os.path.join(root, "var/run"))
        self._link_farm("usrbin", "/usr/bin", {"dropbearkey": DROPBEARKEY_STUB,
                                               "logger": LOGGER_STUB})
        self._link_farm("usrsbin", "/usr/sbin",
                        {"dropbear": DROPBEAR_STUB,
                         "start-stop-daemon": START_STOP_DAEMON_STUB})
        localbin = os.path.join(self.base, "usrlocalbin")
        os.makedirs(localbin)
        self._write_stub(localbin, "extended-config.py", EXTENDED_CONFIG_STUB)
        self.root = root

    def _write_stub(self, directory, name, text):
        path = os.path.join(directory, name)
        with open(path, "w") as fh:
            fh.write(text)
        os.chmod(path, 0o755)

    def _link_farm(self, dirname, hostdir, stubs):
        directory = os.path.join(self.base, dirname)
        os.makedirs(directory)
        for name in os.listdir(hostdir):
            if name in stubs:
                continue
            os.symlink(os.path.join("/host" + hostdir, name),
                       os.path.join(directory, name))
        for name, text in stubs.items():
            self._write_stub(directory, name, text)

    def boot(self):
        """One boot: wipe the tmpfs key dir, keep persistent data, start."""
        run_dir = os.path.join(self.root, "var/run/dropbear")
        shutil.rmtree(run_dir, ignore_errors=True)
        pidfile = os.path.join(self.root, "var/run/dropbear.pid")
        if os.path.exists(pidfile):
            os.remove(pidfile)
        for name in ("dropbear.json", "dropbearkey.json", "ssd.json"):
            path = os.path.join(self.state, name)
            if os.path.exists(path):
                os.remove(path)
        cmd = ["bwrap",
               "--ro-bind", "/usr", "/usr",
               "--ro-bind", "/usr", "/host/usr",
               "--ro-bind", "/bin", "/bin",
               "--ro-bind", "/sbin", "/sbin",
               "--ro-bind", "/lib", "/lib",
               "--ro-bind", "/lib64", "/lib64",
               "--proc", "/proc", "--dev", "/dev",
               # /tmp is a fresh tmpfs inside bwrap by default; the
               # sandbox (and STUB_STATE) lives there, so bind it.
               "--bind", "/tmp", "/tmp",
               # /etc is read-only squashfs on the printer, so the
               # script's `rm -f /etc/dropbear` fails there and the
               # symlink to tmpfs stays; model that with a ro-bind.
               "--ro-bind", os.path.join(self.root, "etc"), "/etc",
               "--bind", os.path.join(self.root, "home"), "/home",
               "--bind", os.path.join(self.root, "var"), "/var",
               "--bind", os.path.join(self.base, "usrbin"), "/usr/bin",
               "--bind", os.path.join(self.base, "usrsbin"), "/usr/sbin",
               "--bind", os.path.join(self.base, "usrlocalbin"),
               "/usr/local/bin",
               "--setenv", "STUB_STATE", self.state,
               "--setenv", "PATH",
               "/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin",
               "/etc/init.d/S50dropbear", "start"]
        proc = run(cmd)
        if proc.returncode != 0:
            raise SystemExit("S50dropbear start failed:\n%s\n%s"
                             % (proc.stdout, proc.stderr))
        return self._read_state()

    def _read_state(self):
        out = {}
        for name in ("dropbear", "dropbearkey", "ssd"):
            path = os.path.join(self.state, name + ".json")
            out[name] = []
            if os.path.exists(path):
                with open(path) as fh:
                    out[name] = [json.loads(line) for line in fh if line.strip()]
        return out

    def persistent_key_path(self):
        return os.path.join(self.root, "home/lava/printer_data/dropbear/"
                                       "dropbear_ed25519_host_key")

    def legacy_key_path(self):
        return os.path.join(self.root, "home/lava/printer_data/config/"
                                       "extended/dropbear_ed25519_host_key")

    def cleanup(self):
        shutil.rmtree(self.base, ignore_errors=True)


def main():
    stock = DEFAULT_STOCK
    if "--stock" in sys.argv:
        stock = sys.argv[sys.argv.index("--stock") + 1]
    if not os.path.isfile(stock):
        print("stock S50dropbear not found: %s" % stock)
        print("run `make extract` first, or pass --stock PATH")
        return 2

    workdir = tempfile.mkdtemp(prefix="ssh-key-patches-")
    print("== patch application (same flags as create_firmware.sh) ==")
    patched = build_script(stock, [PATCH_01_COMMON, PATCH_01, PATCH_02],
                           os.path.join(workdir, "patched"))
    check("patches 01+02 apply cleanly with -F 0, sh -n passes", True)
    unpatched = build_script(stock, [PATCH_01_COMMON, PATCH_01],
                             os.path.join(workdir, "unpatched"))
    check("patch 01 alone applies cleanly (negative-control input)", True)

    if not shutil.which("bwrap"):
        print("== behavioural simulation SKIPPED: bwrap not found ==")
        print("patch application passed; run on Linux with bwrap for the "
              "behavioural checks")
        return 0 if not _failures else 1

    print("== patched script: first boot, then reboot ==")
    sb = Sandbox(patched)
    try:
        # Seed a legacy key in the UI-served config directory, as an
        # earlier build of this patch would have left behind.
        legacy = sb.legacy_key_path()
        os.makedirs(os.path.dirname(legacy), exist_ok=True)
        with open(legacy, "wb") as fh:
            fh.write(b"legacy-exposed-key")
        boot1 = sb.boot()
        check("legacy UI-exposed key is deleted, never reused",
              not os.path.exists(legacy))
        check("persistent key is NOT under the UI-served config root",
              "/printer_data/config/" not in PERSISTENT_KEY)
        key_dir = os.path.dirname(sb.persistent_key_path())
        if os.path.isdir(key_dir):
            check("persistent key directory is mode 0700",
                  stat.S_IMODE(os.stat(key_dir).st_mode) == 0o700)
        key = sb.persistent_key_path()
        check("first boot generates the persistent key",
              os.path.isfile(key), "key missing: %s" % key)
        if os.path.isfile(key):
            check("persistent key is mode 0600",
                  stat.S_IMODE(os.stat(key).st_mode) == 0o600)
        check("dropbearkey runs once on first boot",
              len(boot1["dropbearkey"]) == 1,
              "calls: %s" % boot1["dropbearkey"])
        check("dropbear is told the persistent path (-r)",
              bool(boot1["dropbear"]) and
              boot1["dropbear"][0]["rfile"] == PERSISTENT_KEY,
              "argv: %s" % boot1["dropbear"])
        fp1 = boot1["dropbear"][0]["fingerprint"] if boot1["dropbear"] else None
        check("first boot serves the persistent key",
              bool(boot1["dropbear"]) and
              boot1["dropbear"][0]["served"] == PERSISTENT_KEY,
              "served: %s" % boot1["dropbear"])

        boot2 = sb.boot()
        check("second boot does not regenerate the key",
              len(boot2["dropbearkey"]) == 0,
              "calls: %s" % boot2["dropbearkey"])
        fp2 = boot2["dropbear"][0]["fingerprint"] if boot2["dropbear"] else None
        check("second boot serves the SAME key (fingerprint unchanged)",
              fp1 is not None and fp1 == fp2, "%s vs %s" % (fp1, fp2))
        check("second boot still passes -r",
              bool(boot2["dropbear"]) and
              boot2["dropbear"][0]["rfile"] == PERSISTENT_KEY)
    finally:
        sb.cleanup()

    print("== negative control: unpatched script (patch 01 only) ==")
    sb = Sandbox(unpatched)
    try:
        boot1 = sb.boot()
        boot2 = sb.boot()
        fp1 = boot1["dropbear"][0]["fingerprint"] if boot1["dropbear"] else None
        fp2 = boot2["dropbear"][0]["fingerprint"] if boot2["dropbear"] else None
        check("without the fix the served key CHANGES across boots",
              fp1 is not None and fp2 is not None and fp1 != fp2,
              "%s vs %s" % (fp1, fp2))
        check("without the fix dropbear gets no -r flag",
              bool(boot1["dropbear"]) and
              boot1["dropbear"][0]["rfile"] is None,
              "argv: %s" % boot1["dropbear"])
        check("without the fix the key is served from tmpfs (/etc/dropbear)",
              bool(boot1["dropbear"]) and
              boot1["dropbear"][0]["served"] == DEFAULT_KEY,
              "served: %s" % boot1["dropbear"])
    finally:
        sb.cleanup()

    shutil.rmtree(workdir, ignore_errors=True)
    print("== %d passed, %d failed ==" % (_passes, len(_failures)))
    return 1 if _failures else 0


if __name__ == "__main__":
    sys.exit(main())
