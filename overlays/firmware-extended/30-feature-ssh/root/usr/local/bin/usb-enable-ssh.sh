#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Turns SSH on from a USB drive and writes a log of the result back to the drive.
# Called by `S49extended-config` when `enable-ssh.txt` is on the drive. Sets `ssh: true`,
# then leaves a background check that waits for `S50dropbear`, connects to port 22 and
# reads the SSH banner, writes the result and unmounts the drive.

UDISK="${UDISK:-/mnt/udisk}"
EXTENDED_CFG="${EXTENDED_CFG:-/home/lava/printer_data/config/extended/extended2.cfg}"
CONFIG_TOOL="${CONFIG_TOOL:-/usr/local/bin/extended-config.py}"
LOG="$UDISK/enable-ssh-log.txt"
SSH_PORT=22
TIMEOUT=90   # seconds to wait for SSH before reporting a failure
INTERVAL=2

log() {
    echo "$(date -u '+%Y-%m-%d %H:%M:%S UTC') $*" >> "$LOG"
}

uptime_s() {
    cut -d' ' -f1 /proc/uptime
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
    log "Writing log and unmounting the USB drive. It can be removed when the printer has finished starting."
    sync
    if ! err=$(umount "$UDISK" 2>&1); then
        log "Unmount failed: $err"
        sync
    fi
}

verify() {
    log "Waiting up to ${TIMEOUT} s for SSH to accept connections on port $SSH_PORT"
    waited=0
    while [ "$waited" -lt "$TIMEOUT" ]; do
        if banner 127.0.0.1 >/dev/null 2>&1 && [ -n "$(lan_ips)" ]; then
            break
        fi
        sleep "$INTERVAL"
        waited=$((waited + INTERVAL))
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

    if out=$(banner 127.0.0.1); then
        log "Connection to 127.0.0.1:$SSH_PORT answered: $out"
    else
        log "FAIL: connection to 127.0.0.1:$SSH_PORT: $out"
    fi

    log "Hostname: $(hostname 2>/dev/null)"
    ips=$(lan_ips)
    lan_ok=0
    if [ -z "$ips" ]; then
        log "FAIL: the printer has no network address, so it can't be reached over SSH. Check Wi-Fi or the Ethernet cable."
    fi
    ip -4 -o addr show 2>/dev/null | awk '$2 != "lo" {print $2, $4}' | while read -r iface addr; do
        log "Interface $iface: $addr"
    done
    log "Default route: $(ip route show default 2>/dev/null | head -n 1)"
    for ip in $ips; do
        if out=$(banner "$ip"); then
            log "Connection to $ip:$SSH_PORT answered: $out"
            lan_ok=1
        else
            log "FAIL: connection to $ip:$SSH_PORT: $out"
        fi
    done

    if [ "$lan_ok" = 1 ]; then
        log "RESULT: SSH is running and accepts connections on the printer's own network address."
        log "If that still fails from your computer, the problem is between the computer and the printer, for example a different network, VLAN, guest Wi-Fi or a firewall."
    else
        log "RESULT: SSH could not be confirmed. See the FAIL lines above."
    fi
    finish
}

: > "$LOG"
log "Time since boot: $(uptime_s) s"
log "Found enable-ssh.txt on the USB drive"

rm -f "$UDISK/enable-ssh.txt" "$UDISK/enable-ssh.txt.txt"
log "Deleted enable-ssh.txt from the USB drive"

if err=$("$CONFIG_TOOL" add "$EXTENDED_CFG" remote_access ssh true 2>&1); then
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
sync

# S50dropbear starts after this script returns, so check it in the background.
verify </dev/null >/dev/null 2>&1 &
