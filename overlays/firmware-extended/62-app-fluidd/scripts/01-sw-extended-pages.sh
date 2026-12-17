#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

set -eo pipefail

SW="$ROOTFS_DIR/home/lava/fluidd/sw.js"

# Keep the service worker away from the pages nginx serves next to the web
# interface (fluidd.d/*.conf), or it answers them with the app shell (HTTPS only).
# The denylist must be there once, so an update that moves it stops the build.
[[ "$(grep -o -F 'denylist:[' "$SW" | wc -l)" -eq 1 ]] || { echo "ERROR: service worker denylist not found once in $SW"; exit 1; }
sed -i 's#denylist:\[#&/^\\/(firmware-config|screen|filament|https-check|multiace|detect-http)(\\/|$)/,#' "$SW"

# A new revision for each firmware build: the service worker keeps serving its
# cached index.html until the revision changes, so browsers fetch it again after
# an upgrade, with what nginx injects into it.
[[ "$(grep -o -E '"revision":"[0-9a-f]+","url":"index\.html"' "$SW" | wc -l)" -eq 1 ]] || { echo "ERROR: index.html revision not found once in $SW"; exit 1; }
REV="$({ git -C "$ROOT_DIR" rev-parse HEAD; cat "$ROOTFS_DIR/home/lava/fluidd/index.html"; } | md5sum | cut -d' ' -f1)"
sed -i -E 's#"revision":"[0-9a-f]+"(,"url":"index\.html")#"revision":"'"$REV"'"\1#' "$SW"
