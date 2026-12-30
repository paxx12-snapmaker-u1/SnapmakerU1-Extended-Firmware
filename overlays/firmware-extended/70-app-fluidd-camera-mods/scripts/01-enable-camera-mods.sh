#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @intensivecarebear80

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

set -eo pipefail

INDEX="$ROOTFS_DIR/home/lava/fluidd/index.html"

echo ">> Adding the camera mods loader to Fluidd..."
if [[ ! -f "$INDEX" ]]; then
  echo "ERROR: fluidd not found at $INDEX"
  exit 1
fi
if ! grep -q 'camera-mods.js' "$INDEX"; then
  sed -i 's#</body>#<script src="camera-mods.js"></script></body>#' "$INDEX"
fi
grep -q 'camera-mods.js' "$INDEX" || { echo "ERROR: could not add camera-mods.js to $INDEX"; exit 1; }
