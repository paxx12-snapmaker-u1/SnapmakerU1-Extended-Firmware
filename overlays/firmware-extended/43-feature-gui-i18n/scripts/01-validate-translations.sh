#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <rootfs-dir>"
  exit 1
fi

set -eo pipefail

OVERLAY="$(realpath "$(dirname "$0")/..")"

echo ">> Checking touchscreen translations against the stock firmware"
python3 -I "$OVERLAY/scripts/validate_translations.py" "$1" \
  "$OVERLAY/root/usr/local/share/gui-i18n" \
  "$OVERLAY/root/etc/hooks/lmd.d/35-gui-i18n.sh" \
  "$OVERLAY/root/usr/local/share/firmware-config/functions/26_settings_snapmaker_components_gui_language.yaml"
