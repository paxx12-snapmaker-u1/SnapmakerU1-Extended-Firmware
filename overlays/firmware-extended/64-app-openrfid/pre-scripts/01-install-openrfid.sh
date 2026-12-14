#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

GIT_URL=https://github.com/suchmememanyskill/OpenRFID.git
GIT_SHA=302f63e32b30c41dc47792b5351650d88bb48c2a

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

set -eo pipefail

TARGET_DIR="$CACHE_DIR/OpenRFID"
cache_git.sh "$TARGET_DIR" "$GIT_URL" "$GIT_SHA"

echo ">> Installing OpenRFID..."
cd "$TARGET_DIR"
make install DESTDIR="$ROOTFS_DIR/usr/local/share/openrfid"
echo ">> OpenRFID installation completed successfully."

# Fixes #660: vendor the Moonraker unix-socket exporter (overlay 18) until upstream
# OpenRFID PR #45 merges. The stock webhook_exporter posts to Moonraker over HTTP
# with no auth header, which Moonraker rejects once force_logins is enabled; the
# socket exporter talks JSON-RPC over moonraker.sock, which Moonraker treats as
# trusted, so no API key is needed. Overlay 18 runs before this overlay, so its
# patches/ cannot touch the OpenRFID tree (installed here) -- install the vendored
# files here instead.
VENDOR_DIR="$ROOT_DIR/overlays/firmware-extended/18-openrfid-socket-exporter/vendor"
if [[ ! -f "$VENDOR_DIR/moonraker_socket.py" ]] || [[ ! -f "$VENDOR_DIR/01-register-moonraker-socket-exporter.patch" ]]; then
  echo "Error: moonraker_socket exporter vendor files missing in $VENDOR_DIR"
  exit 1
fi
echo ">> Installing vendored moonraker_socket exporter (overlay 18, fixes #660)..."
cp "$VENDOR_DIR/moonraker_socket.py" "$ROOTFS_DIR/usr/local/share/openrfid/exporters/moonraker_socket.py"
patch -F 0 --no-backup-if-mismatch -d "$ROOTFS_DIR/usr/local/share/openrfid" -p1 < "$VENDOR_DIR/01-register-moonraker-socket-exporter.patch"
echo ">> moonraker_socket exporter installed successfully."
