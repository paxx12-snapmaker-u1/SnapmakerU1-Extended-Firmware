#!/usr/bin/env python3
"""Harness for #860/#716: HelixScreen `themes/` permissions break Moonraker's scan.

Stdlib only. Operates on temp dirs; never touches the printer or any live
path. It does NOT source or execute the hook scripts (they are sourced by the
printer's init scripts as root); it verifies:

  1. The mechanism: a process with umask 027 doing mkdir(0755) — exactly what
     HelixScreen's hfs::create_directories does — produces a 0750 directory
     that a non-owner, non-group user (lava) cannot list. This is the negative
     control: the unpatched path leaves the dir unreadable by lava.
  2. The repair target state: applying the fix's stated modes (dirs 755,
     files 644, owner lava) to such a bad tree makes every entry listable /
     readable by "other" (lava is neither owner nor group of a root-owned
     tree), i.e. Moonraker's os.listdir() succeeds.
  3. The hook files in this overlay statically contain the exact repair, are
     gated on start, never `exit` (a hook that exits blocks its service), and
     the lmd hook's GUI bind-mount logic is intact.

Note: an exact-diff check proving the lmd hook differs from the pre-fix hook
only in the config-dir block was run pre-commit against the pre-fix file
(26/26 incl. that check); it cannot run in-repo once the fix has landed,
because the pre-fix hook no longer exists here.

Run:  python3 test_helixscreen_themes_perms.py
Exit 0 = all pass. No arguments, no network, no root needed (mode-bit
assertions stand in for a real `lava` user; chown itself is verified only
statically, since the harness cannot chown to a user that does not exist
in this VM).
"""

import os
import stat
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
LMD_HOOK = os.path.join(HERE, "..", "root", "etc", "hooks", "lmd.d",
                        "30-helixscreen.sh")
MOON_HOOK = os.path.join(HERE, "..", "root", "etc", "hooks", "moonraker.d",
                         "30-helixscreen-themes.sh")

FAILURES = []


def check(name, cond, detail=""):
    print(f"{'PASS' if cond else 'FAIL'}  {name}" + (f"  ({detail})" if detail and not cond else ""))
    if not cond:
        FAILURES.append(name)


def mode_of(path):
    return stat.S_IMODE(os.stat(path).st_mode)


def other_can_list(mode):
    """lava is neither owner nor group of a root-owned tree, so it needs
    other read+execute on dirs, other read on files."""
    return (mode & 0o005) == 0o005


def other_can_read(mode):
    return (mode & 0o004) == 0o004


# --- 1. Mechanism: umask 027 + mkdir(0755) == 0750, unreadable by lava ---
with tempfile.TemporaryDirectory() as tmp:
    # Mirrors HelixScreen's hfs::create_directories: ::mkdir(path, 0755).
    subprocess.run(
        ["sh", "-c", 'umask 027; mkdir -p "$1/helixscreen/themes"; umask 027; : > "$1/helixscreen/themes/nord.json"',
         "sh", tmp],
        check=True,
    )
    themes = os.path.join(tmp, "helixscreen", "themes")
    theme_file = os.path.join(themes, "nord.json")
    check("mechanism: mkdir(0755) under umask 027 yields 0750",
          mode_of(themes) == 0o750, f"got {oct(mode_of(themes))}")
    check("mechanism: file created under umask 027 yields 0640",
          mode_of(theme_file) == 0o640, f"got {oct(mode_of(theme_file))}")
    check("NEGATIVE CONTROL: unpatched 0750 themes/ is NOT listable by lava (other)",
          not other_can_list(mode_of(themes)))
    check("NEGATIVE CONTROL: unpatched 0640 theme file is NOT readable by lava (other)",
          not other_can_read(mode_of(theme_file)))

    # --- 2. Repair target state: dirs 755 / files 644 -> lava can list+read ---
    for dirpath, _dirnames, filenames in os.walk(os.path.join(tmp, "helixscreen")):
        os.chmod(dirpath, 0o755)
        for fn in filenames:
            os.chmod(os.path.join(dirpath, fn), 0o644)
    check("repair: themes/ becomes 0755", mode_of(themes) == 0o755)
    check("repair: themes/ IS listable by lava (other)",
          other_can_list(mode_of(themes)))
    check("repair: theme file IS readable by lava (other)",
          other_can_read(mode_of(theme_file)))

# --- 3. Static checks on the hook files in this overlay ---
for path in (LMD_HOOK, MOON_HOOK):
    check(f"syntax: sh -n parses {os.path.basename(path)}",
          subprocess.run(["sh", "-n", path]).returncode == 0)

lmd = open(LMD_HOOK).read()
moon = open(MOON_HOOK).read()

check("moonraker hook: gates on start", 'if [ "$1" = start ]' in moon)
check("moonraker hook: guards on dir existing", 'if [ -d "$HELIX_CFG_DIR" ]' in moon)
check("moonraker hook: chowns tree to lava:lava",
      'chown -R lava:lava "$HELIX_CFG_DIR"' in moon)
check("moonraker hook: chmods dirs 755",
      r'find "$HELIX_CFG_DIR" -type d -exec chmod 755 {} \;' in moon)
check("moonraker hook: chmods files 644",
      r'find "$HELIX_CFG_DIR" -type f -exec chmod 644 {} \;' in moon)
check("moonraker hook: unsets its variable", 'unset HELIX_CFG_DIR' in moon)
check("moonraker hook: never exits (would block Moonraker)",
      "\nexit" not in moon and not moon.startswith("exit"))

check("lmd hook: pre-creates themes/", 'mkdir -p "$HELIX_CFG_DIR/themes"' in lmd)
check("lmd hook: chowns tree to lava:lava",
      'chown -R lava:lava "$HELIX_CFG_DIR"' in lmd)
check("lmd hook: chmods dirs 755",
      r'find "$HELIX_CFG_DIR" -type d -exec chmod 755 {} \;' in lmd)
check("lmd hook: chmods files 644",
      r'find "$HELIX_CFG_DIR" -type f -exec chmod 644 {} \;' in lmd)
check("lmd hook: no longer gates the chown on dir-not-existing",
      'if [ ! -d "$HELIX_CFG_DIR" ]' not in lmd)
check("lmd hook: never exits (would block lmd)",
      "\nexit" not in lmd and not lmd.startswith("exit"))

# The lmd hook's primary job (bind-mounting the GUI) must be untouched.
for needle in ('mount -o ro --bind "$HELIX_ROOT/bin/helix-screen" "$HELIX_GUI"',
               'umount "$HELIX_GUI" || umount -l "$HELIX_GUI"',
               'export HELIX_CONFIG_DIR="$HELIX_CFG_DIR"'):
    check(f"lmd hook: GUI logic intact ({needle[:40]}...)", needle in lmd)

print()
if FAILURES:
    print(f"{len(FAILURES)} FAILURES: {FAILURES}")
    sys.exit(1)
print("ALL CHECKS PASSED")
