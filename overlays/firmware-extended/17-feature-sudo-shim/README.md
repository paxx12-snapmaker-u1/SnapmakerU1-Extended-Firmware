# 17-feature-sudo-shim

Ships a minimal, allowlisted `sudo` replacement so Fluidd's host
reboot/shutdown works on this firmware.

Base: stock Snapmaker firmware `2.1.2.159` (`vars.mk`); the Moonraker
in the stock rootfs is Snapmaker's fork, run as user `lava`.

## The bug — fixes [#783](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/issues/783)

Fluidd's Host → reboot/shutdown does nothing. `moonraker.log`:

```text
shell_command: Command (sudo systemctl reboot) failed
FileNotFoundError: [Errno 2] No such file or directory: 'sudo'
```

The U1 firmware is Buildroot with BusyBox init: there is no `sudo`
binary and no `systemctl`, and `[machine] provider = none`. Reboot
from Paxx Firmware Config works because it calls `/sbin/reboot`
directly (`02-firmware-config/.../22_actions_system.yaml`).

## Mechanism (verified from the stock code, not assumed)

Stock `home/lava/moonraker/moonraker/components/machine.py`:

- `Machine.exec_sudo_command()` (line ~590) runs `sudo <command>`
  (or `sudo -S <command>` when a sudo password is configured).
- `BaseProvider.reboot()` (line ~1173, the class used for
  `provider = none`) runs `sudo systemctl reboot`.
- `BaseProvider.shutdown()` (line ~1170) runs
  `sudo systemctl poweroff` (or `sudo systemctl halt` when
  `shutdown_action: halt`).
- `BaseProvider.do_service_action()` raises 503, so with
  `provider = none` reboot/shutdown are the ONLY commands Moonraker
  ever routes through sudo. (Upstream Moonraker has a bare
  `reboot`/`poweroff` fallback when `systemctl` is absent; the stock
  fork does not — it hardcodes the `systemctl` form.)
- Moonraker runs as user `lava` (stock `/etc/init.d/S61moonraker`:
  `start-stop-daemon -c lava`), and `/sbin/reboot`, `/sbin/poweroff`,
  `/sbin/halt` are BusyBox applets needing root.

So the fix is a `sudo` binary that (a) exists, (b) translates the
`systemctl` power commands to the BusyBox targets, and (c) runs them
as root. A shell script cannot do (c) — scripts cannot be setuid —
so the shim is a small compiled C binary, installed setuid root
(mode `4755`, `root:root`) at `/usr/bin/sudo`.

## What ships

- `src/sudo-shim.c` — the shim. Exact-argv allowlist only, no shell,
  no PATH lookup, no extra arguments:

  | Invocation | Executes |
  |---|---|
  | `systemctl reboot` | `/sbin/reboot` |
  | `systemctl poweroff` | `/sbin/poweroff` |
  | `systemctl halt` | `/sbin/halt` |
  | `reboot` / `poweroff` / `halt` | the matching `/sbin/…` |
  | `sudo -S <any of the above>` | same (see below) |

  Everything else — `systemctl restart …`, `systemctl --version`,
  `ls /root`, any shell, any flag or extra argument — is refused
  with exit code 1 and a message on stderr. Nothing is ever executed
  except the three fixed power commands.

- `scripts/01-build-sudo-shim.sh` — cross-compiles the shim with
  `aarch64-linux-gnu-gcc` from the dev image (see
  `.github/dev/Dockerfile`; the same toolchain the
  toolhead-simulator overlay already uses), statically linked so it
  has no runtime libc dependency, and installs it with
  `install -m 4755 -o root -g root`. The script verifies the
  installed mode/owner and aborts the build otherwise.
  `SUDO_SHIM_CC` overrides the compiler for local testing only.

## Design notes

- **Why setuid, and why it is safe here.** The privilege the shim
  grants is exactly one thing: rebooting, halting, or powering off
  the printer — the operations Fluidd's Host menu already offers to
  any authenticated Fluidd user. The allowlist is the authorization;
  there is no general root shell, no command injection surface (fixed
  argv, `execv` on absolute paths), and no configuration to get
  wrong. The stock rootfs already ships setuid-root binaries on the
  same mechanism (`/bin/busybox` itself is mode 4755, as are `ping`,
  `fusermount3`, and `dbus-daemon-launch-helper`).
- **Why `-S` is accepted and its password ignored.** Moonraker
  passes `sudo -S <command>` only when a sudo password is configured
  (stock has none). The password would protect nothing here — the
  only runnable commands are the power commands — so the shim skips
  the flag and never reads stdin.
- **Deliberately not covered.** `systemctl --version` and
  `ls /root` are used only by Moonraker's `/machine/sudo/info` probe
  and the sudo-password endpoint, never by reboot/shutdown, so the
  shim refuses them. `/machine/sudo/info` therefore keeps reporting
  `sudo_access: false`, exactly as it does today with no sudo binary
  at all — cosmetic, unchanged. Service actions (`systemctl restart
  moonraker` etc.) stay unavailable, as `provider = none` already
  reports them (503); the printer's own service restarts live in
  Firmware Config (`21_actions_services.yaml`, direct
  `/etc/init.d/S6*` calls) and are untouched by this change.
- **No Moonraker patch.** Patching the fork's `machine.py` to drop
  the `sudo` prefix would rely on BusyBox's setuid behaviour for the
  `lava` user and would fight upstream on every Moonraker bump. The
  shim fixes the missing binary the log complains about and leaves
  Moonraker alone.

## Tests

`test/sudo_shim_test.py` is a stdlib-only harness (see
`test/README.md`): 9 positive cases (every allowed invocation
executes exactly the expected power target) and 23 negative cases
(everything else refused, nothing executed), run against the real
`sudo-shim.c` compiled natively with fake recorder targets — plus a
`--mode stock` negative control that reproduces the reported
`FileNotFoundError: 'sudo'` with a PATH containing no sudo and
confirms the stock rootfs has neither `/usr/bin/sudo` nor
`/usr/bin/systemctl`. No printer needed.
