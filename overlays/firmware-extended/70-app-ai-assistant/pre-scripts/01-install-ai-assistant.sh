#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

set -eo pipefail

# The daemon and the panel: /usr/local/share/ai-assistant and /usr/local/bin/ai-assistant
echo ">> Installing ai-assistant"
make -C "$ROOT_DIR/deps/ai-assistant" install DESTDIR="$ROOTFS_DIR" PREFIX=/usr/local
