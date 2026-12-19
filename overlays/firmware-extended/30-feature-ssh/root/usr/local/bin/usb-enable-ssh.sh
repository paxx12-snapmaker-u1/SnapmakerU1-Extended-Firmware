#!/bin/sh
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Called by `S49extended-config` when `enable-ssh.txt` is on the USB drive.
# Sets `ssh: true` in `extended2.cfg`, then, in the background, checks that SSH
# answers, logs the result to the drive and to the printer, and unmounts the drive.

UDISK=/mnt/udisk
CFG=/home/lava/printer_data/config/extended/extended2.cfg
USB_LOG="$UDISK/enable-ssh-log.txt"
PRINTER_LOG=/home/lava/printer_data/logs/enable-ssh.log
TIMEOUT=90   # seconds to wait for SSH and an IP address

log() {
    line="$(date -u '+%Y-%m-%d %H:%M:%S UTC') $*"
    [ -n "$USB_LOG" ] && echo "$line" >> "$USB_LOG"
    echo "$line" >> "$PRINTER_LOG"
}

# Prints the first line the SSH server sends on 127.0.0.1:22, such as `SSH-2.0-dropbear`
banner() {
    python3 -c '
import socket, sys
try:
    s = socket.create_connection(("127.0.0.1", 22), timeout=5)
    print(s.recv(255).split(b"\n")[0].decode(errors="replace").strip())
except Exception as e:
    print(e)
    sys.exit(1)
'
}

# The printer's IPv4 addresses, except loopback
ips() {
    ip -4 -o addr show 2>/dev/null | awk '$2 != "lo" {split($4, a, "/"); printf "%s ", a[1]}'
}

check() {
    end=$(( $(cut -d. -f1 /proc/uptime) + TIMEOUT ))
    # Wait until SSH answers and the printer has an IP address, or until the timeout
    until { banner 2>/dev/null | grep -q '^SSH-' && [ -n "$(ips)" ]; } || [ "$(cut -d. -f1 /proc/uptime)" -ge "$end" ]; do
        sleep 2
    done
    log "Time since boot: $(cut -d' ' -f1 /proc/uptime) s"

    if pidof dropbear >/dev/null; then
        log "dropbear is running"
    else
        log "FAIL: dropbear is not running"
    fi

    answer=$(banner 2>&1)
    log "SSH answered: $answer"
    addrs=$(ips)
    log "Printer IP addresses: ${addrs:-none}"

    case "$answer" in
        SSH-*) log "RESULT: SSH is on" ;;
        "")    log "RESULT: could not run the SSH check (python3)" ;;
        *)     log "RESULT: FAIL, SSH did not answer" ;;
    esac

    log "Unmounting the USB drive"
    sync
    umount "$UDISK" 2>/dev/null || { log "Unmount failed"; sync; }
}

# First, before anything else: set `ssh: true`. This is the part that matters; the
# logging and the check below only report on it. Uses only `awk` and `mv`.
# In the [remote_access] section, blank lines included, replace the first
# `ssh` line, drop duplicates, add the key or the section if missing.
if awk '
    NR == FNR {
        if ($0 ~ /^[ \t]*\[.*\][ \t]*$/) s = ($0 ~ /^[ \t]*\[[ \t]*remote_access[ \t]*\][ \t]*$/)
        else if (s && $0 ~ /^[ \t]*ssh[ \t]*[=:]/) has = 1
        next
    }
    /^[ \t]*\[.*\][ \t]*$/ {
        s = ($0 ~ /^[ \t]*\[[ \t]*remote_access[ \t]*\][ \t]*$/)
        print
        if (s) { seen = 1; if (!has) { print "ssh: true"; done = 1 } }
        next
    }
    s && /^[ \t]*ssh[ \t]*[=:]/ { if (!done) { print "ssh: true"; done = 1 }; next }
    { print }
    END { if (!seen) { print ""; print "[remote_access]"; print "ssh: true" } }
' "$CFG" "$CFG" > "$CFG.tmp" && mv "$CFG.tmp" "$CFG"; then
    edited=1
else
    edited=0
fi

mkdir -p "$(dirname "$PRINTER_LOG")"
echo "" >> "$PRINTER_LOG"

# Remove an old log first: never write through a symlink on the drive
rm -f "$USB_LOG"
if [ -e "$USB_LOG" ] || [ -L "$USB_LOG" ]; then
    USB_LOG=""
fi

log "Time since boot: $(cut -d' ' -f1 /proc/uptime) s"
log "Found enable-ssh.txt"
if [ "$edited" = 1 ]; then
    log "Set ssh: true in extended2.cfg"
else
    log "FAIL: could not write extended2.cfg"
fi

rm -f "$UDISK/enable-ssh.txt" "$UDISK/enable-ssh.txt.txt"
log "Deleted enable-ssh.txt"
sync

# S50dropbear starts SSH after this script returns, so check in the background
check </dev/null >/dev/null 2>&1 &
