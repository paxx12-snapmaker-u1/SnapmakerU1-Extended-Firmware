#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Turns SSH on from a USB drive and logs the result to the drive and to the printer.
# Called by `S49extended-config` when `enable-ssh.txt` is on the drive. Sets `ssh: true`,
# then leaves a background check that waits for `S50dropbear`, connects to port 22 and
# reads the SSH banner, writes the result and unmounts the drive.

UDISK=/mnt/udisk
EXTENDED_CFG=/home/lava/printer_data/config/extended/extended2.cfg
CONFIG_TOOL=/usr/local/bin/extended-config.py
USB_LOG="$UDISK/enable-ssh-log.txt"
PRINTER_LOG_DIR=/home/lava/printer_data/logs
PRINTER_LOG="$PRINTER_LOG_DIR/enable-ssh.log"
SSH_PORT=22
TIMEOUT=60   # seconds after this script starts to wait for SSH
INTERVAL=2

log() {
    line="$(date -u '+%Y-%m-%d %H:%M:%S UTC') $*"
    [ -n "$USB_LOG" ] && echo "$line" >> "$USB_LOG"
    [ -n "$PRINTER_LOG" ] && echo "$line" >> "$PRINTER_LOG"
}

uptime_s() {
    cut -d' ' -f1 /proc/uptime
}

# Whole seconds since boot, for the timeout
uptime_int() {
    cut -d. -f1 /proc/uptime
}

# IPv4 addresses of every interface except loopback, one per line
lan_ips() {
    ip -4 -o addr show 2>/dev/null | awk '$2 != "lo" {split($4, a, "/"); print a[1]}'
}

dropbear_pids() {
    for c in /proc/[0-9]*/comm; do
        [ "$(cat "$c" 2>/dev/null)" = dropbear ] && basename "$(dirname "$c")"
    done | tr '\n' ' ' | sed 's/ $//'
}

# True if something listens on $SSH_PORT (IPv4 or IPv6). State 0A is LISTEN.
port_listening() {
    hex=$(printf '%04X' "$SSH_PORT")
    cat /proc/net/tcp /proc/net/tcp6 2>/dev/null | awk -v p=":$hex" '$2 ~ p"$" && $4 == "0A" {f=1} END {exit !f}'
}

# Connects to $1:$SSH_PORT and prints the server's identification line, such as
# `SSH-2.0-dropbear`. The server sends binary key exchange data right after that
# line, so only the first line is kept. Exits non-zero with the error on failure.
banner() {
    python3 - "$1" "$SSH_PORT" <<'EOF'
import socket, sys
try:
    s = socket.create_connection((sys.argv[1], int(sys.argv[2])), timeout=5)
    s.settimeout(5)
    line = s.recv(255).split(b"\n", 1)[0].decode(errors="replace").strip()
    s.close()
except Exception as e:
    print(e)
    sys.exit(1)
print(line)
sys.exit(0 if line.startswith("SSH-") else 1)
EOF
}

finish() {
    log "Unmounting the USB drive"
    sync
    if ! err=$(umount "$UDISK" 2>&1); then
        log "Unmount failed: $err"
        sync
    fi
}

verify() {
    log "Waiting up to ${TIMEOUT} s for SSH to answer on 127.0.0.1:$SSH_PORT"
    deadline=$(( $(uptime_int) + TIMEOUT ))
    while [ "$(uptime_int)" -lt "$deadline" ]; do
        banner 127.0.0.1 >/dev/null 2>&1 && break
        sleep "$INTERVAL"
    done
    log "Time since boot when the checks ran: $(uptime_s) s"

    pids=$(dropbear_pids)
    if [ -n "$pids" ]; then
        log "dropbear process running: PID $pids"
    else
        log "FAIL: no dropbear process is running"
    fi

    if port_listening; then
        log "Port $SSH_PORT is listening"
    else
        log "FAIL: nothing is listening on port $SSH_PORT"
    fi

    ssh_ok=0
    if out=$(banner 127.0.0.1); then
        log "Connection to 127.0.0.1:$SSH_PORT answered: $out"
        ssh_ok=1
    else
        log "FAIL: connection to 127.0.0.1:$SSH_PORT: $out"
    fi

    ips=$(lan_ips | tr '\n' ' ' | sed 's/ $//')
    log "Printer IP addresses: ${ips:-none}"
    if [ "$ssh_ok" = 1 ]; then
        log "RESULT: SSH is on."
        if [ -z "$ips" ]; then
            log "The printer has no network address, so it can't be reached yet. Connect an Ethernet cable, or set up Wi-Fi."
        else
            log "If you can't connect from your computer, the problem is between the computer and the printer, for example a different network, VLAN, guest Wi-Fi or a firewall."
        fi
    else
        log "RESULT: SSH could not be confirmed. See the FAIL lines above."
    fi
    finish
}

# Sets `ssh: true` in the `[remote_access]` section of extended2.cfg. Searches the whole
# section, blank lines included, replaces the first `ssh:` line and drops any
# duplicates. Adds the key, or the section, if missing.
set_ssh_true() {
    python3 - "$EXTENDED_CFG" <<'EOF'
import os, re, sys
path = sys.argv[1]
header = re.compile(r"^\s*\[.*\]\s*$")
target = re.compile(r"^\s*\[\s*remote_access\s*\]\s*$")
key = re.compile(r"^\s*ssh\s*[=:]")
lines = open(path).readlines() if os.path.exists(path) else []
# Find the section and its first `ssh:` line
start = found = None
for i, line in enumerate(lines):
    if header.match(line):
        if start is not None:
            break
        if target.match(line):
            start = i
    elif start is not None and key.match(line):
        if found is None:
            found = i
            lines[i] = "ssh: true\n"
        else:
            lines[i] = None
lines = [l for l in lines if l is not None]
if start is None:
    if lines and lines[-1].strip():
        lines.append("\n")
    lines += ["[remote_access]\n", "ssh: true\n"]
elif found is None:
    lines.insert(start + 1, "ssh: true\n")
out = lines
with open(path + ".tmp", "w") as f:
    f.writelines(out)
os.replace(path + ".tmp", path)
EOF
}

# The printer log keeps every run; separate them
mkdir -p "$PRINTER_LOG_DIR" 2>/dev/null
if [ -d "$PRINTER_LOG_DIR" ]; then
    echo "" >> "$PRINTER_LOG"
else
    PRINTER_LOG=""
fi

# Never write through a symlink on the drive: as root, that could overwrite a file
# on the printer. Remove an old log first and skip the USB log if that fails.
rm -f "$USB_LOG"
usb_log_blocked=0
if [ -e "$USB_LOG" ] || [ -L "$USB_LOG" ]; then
    USB_LOG=""
    usb_log_blocked=1
else
    : > "$USB_LOG"
fi

log "Time since boot: $(uptime_s) s"
log "Found enable-ssh.txt on the USB drive"
[ "$usb_log_blocked" = 1 ] && log "Could not replace $UDISK/enable-ssh-log.txt, so this run is logged on the printer only"

if err=$(set_ssh_true 2>&1); then
    log "Set ssh: true in $EXTENDED_CFG"
else
    log "FAIL: could not write $EXTENDED_CFG: $err"
fi

value=$("$CONFIG_TOOL" get "$EXTENDED_CFG" remote_access ssh false 2>&1)
if [ "$value" = true ]; then
    log "Read back ssh: $value"
else
    log "FAIL: read back ssh: $value, so S50dropbear will not start SSH"
fi

rm -f "$UDISK/enable-ssh.txt" "$UDISK/enable-ssh.txt.txt"
log "Deleted enable-ssh.txt from the USB drive"
[ -n "$PRINTER_LOG" ] && log "The same log is kept on the printer in $PRINTER_LOG"
sync

# S50dropbear starts after this script returns, so check it in the background.
verify </dev/null >/dev/null 2>&1 &
