/*
 * sudo-shim.c — minimal `sudo` replacement for the Snapmaker U1.
 *
 * SPDX-License-Identifier: GPL-3.0-or-later
 * SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
 *
 * The U1 firmware is Buildroot with BusyBox init: there is no `sudo`
 * binary and no systemd, so Moonraker's reboot/shutdown paths fail
 * (issue #783, moonraker.log: "Command (sudo systemctl reboot) failed …
 * No such file or directory: 'sudo'").
 *
 * Moonraker runs as user `lava` (stock /etc/init.d/S61moonraker uses
 * `start-stop-daemon -c lava`), and the stock Moonraker fork hardcodes
 * the systemd form in machine.py (BaseProvider, provider = none):
 *
 *   reboot()   -> exec_sudo_command("systemctl reboot")
 *   shutdown() -> exec_sudo_command("systemctl poweroff")   [or "halt"]
 *
 * where exec_sudo_command() runs `sudo <command>` (or `sudo -S <command>`
 * when a sudo password is configured). With provider = none,
 * do_service_action() raises 503, so reboot/shutdown are the ONLY
 * commands Moonraker ever routes through sudo on this firmware.
 *
 * This shim is installed as /usr/bin/sudo, setuid root (mode 4755,
 * root:root). A shell script cannot be setuid, and Moonraker runs as
 * the unprivileged `lava` user, so the shim must be a compiled binary
 * to gain the privilege needed for the reboot(2) syscall. It does NOT
 * depend on BusyBox's own setuid bit: it execs the target with an
 * effective uid of 0 itself.
 *
 * ALLOWLIST — exact argv matches only, no shell, no PATH lookup, no
 * extra arguments. Anything else is refused with exit code 1:
 *
 *   systemctl reboot    -> /sbin/reboot
 *   systemctl poweroff  -> /sbin/poweroff
 *   systemctl halt      -> /sbin/halt
 *   reboot              -> /sbin/reboot
 *   poweroff            -> /sbin/poweroff
 *   halt                -> /sbin/halt
 *
 * A single leading `-S` is tolerated (Moonraker passes `sudo -S …`
 * when a sudo password is configured) and ignored: the allowlist
 * itself is the authorization — the only thing this binary can ever
 * run is a power command — so there is nothing a password would
 * protect. The password bytes on stdin are never read.
 *
 * Deliberately NOT covered: `systemctl --version` / `ls /root` (used
 * only by Moonraker's /machine/sudo/info probe and the sudo-password
 * endpoint, never by reboot/shutdown), and any `systemctl restart …`
 * service action (provider = none reports those as unavailable).
 * /machine/sudo/info keeps reporting sudo_access: false, exactly as
 * it does today with no sudo binary at all; that is cosmetic and
 * unchanged by this fix.
 *
 * Build-time test overrides: SUDO_SHIM_REBOOT, SUDO_SHIM_POWEROFF and
 * SUDO_SHIM_HALT replace the exec targets (used by the harness with
 * fake recorder scripts, so tests never reboot the build machine).
 */

#define _POSIX_C_SOURCE 200809L

#include <stdio.h>
#include <string.h>
#include <unistd.h>

#ifndef SUDO_SHIM_REBOOT
#define SUDO_SHIM_REBOOT "/sbin/reboot"
#endif
#ifndef SUDO_SHIM_POWEROFF
#define SUDO_SHIM_POWEROFF "/sbin/poweroff"
#endif
#ifndef SUDO_SHIM_HALT
#define SUDO_SHIM_HALT "/sbin/halt"
#endif

static void refuse(const char *reason)
{
    fprintf(stderr,
            "sudo-shim: refusing %s: only 'systemctl reboot|poweroff|halt' "
            "and bare 'reboot|poweroff|halt' are permitted\n",
            reason);
}

int main(int argc, char *argv[])
{
    int i = 1;

    /* Tolerate Moonraker's `sudo -S <command>` form (sudo password
     * configured). The password on stdin is ignored; see header. */
    if (i < argc && strcmp(argv[i], "-S") == 0)
        i++;

    const char *target = NULL;

    if (i < argc && strcmp(argv[i], "systemctl") == 0) {
        /* systemctl <power-command>, exactly one more argument. */
        if (i + 2 != argc) {
            refuse("systemctl with wrong number of arguments");
            return 1;
        }
        if (strcmp(argv[i + 1], "reboot") == 0)
            target = SUDO_SHIM_REBOOT;
        else if (strcmp(argv[i + 1], "poweroff") == 0)
            target = SUDO_SHIM_POWEROFF;
        else if (strcmp(argv[i + 1], "halt") == 0)
            target = SUDO_SHIM_HALT;
        else {
            refuse("unsupported systemctl subcommand");
            return 1;
        }
    } else if (i + 1 == argc && i < argc) {
        /* Bare power command, exactly one argument. */
        if (strcmp(argv[i], "reboot") == 0)
            target = SUDO_SHIM_REBOOT;
        else if (strcmp(argv[i], "poweroff") == 0)
            target = SUDO_SHIM_POWEROFF;
        else if (strcmp(argv[i], "halt") == 0)
            target = SUDO_SHIM_HALT;
        else {
            refuse("unsupported command");
            return 1;
        }
    } else {
        refuse("unrecognised invocation");
        return 1;
    }

    /* Absolute path, fixed argv, no shell: the target cannot be
     * redirected by PATH, cwd, or extra arguments. */
    char *const exec_argv[] = {(char *)target, NULL};
    execv(target, exec_argv);

    /* execv only returns on failure. */
    perror("sudo-shim: execv failed");
    return 1;
}
