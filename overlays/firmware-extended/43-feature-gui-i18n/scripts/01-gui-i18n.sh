#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Checks that every bundled touchscreen language has the keys of the stock
# English files, then writes the firmware-config setting for the languages.

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <rootfs-dir>"
  exit 1
fi

set -eo pipefail

SCRIPTS="$(realpath "$(dirname "$0")")"
STOCK="$1/home/lava/resource"
I18N="$1/usr/local/share/gui-i18n"
SETTINGS="$1/usr/local/share/firmware-config/functions/26_settings_snapmaker_components_gui_language.yaml"
CONFIG=/oem/printer_data/config/extended/extended2.cfg

echo ">> Checking touchscreen languages against the stock en-GB files"
failed=0
for ui in "$I18N"/locales/*.json; do
  code="$(basename "$ui" .json)"
  if [[ ! "$code" =~ ^[a-z]{2}-[A-Z]{2}$ ]]; then
    echo "   $ui: not named like pl-PL.json"
    failed=1
    continue
  fi
  if python3 -I "$SCRIPTS/compare_keys.py" "$STOCK/locales/en-GB.json" "$ui" &&
    python3 -I "$SCRIPTS/compare_keys.py" "$STOCK/text/exception_en-GB.json" "$I18N/text/exception_$code.json"; then
    echo "OK $code"
  else
    failed=1
  fi
done
if [[ "$failed" != 0 ]]; then
  echo "!! Update the touchscreen languages for this stock firmware"
  exit 1
fi

# One option per language, appended to the template: <code> <name>. Strings
# are written as JSON, which YAML reads as double-quoted scalars.
option() {
  local cmd="/usr/local/bin/extended-config.py add $CONFIG components gui_language $1
echo \"\"
echo \">> $2 ($1) selected. Restarting the touchscreen UI...\"
/etc/init.d/S90lmd restart"
  local confirm="Show $2 on the touchscreen?

Select English on the touchscreen to see it. Only the stock Snapmaker UI is translated, not HelixScreen.

The touchscreen UI restarts to apply the change."
  cat <<YAML
          $1:
            label: $(jq -n --arg s "$2 ($1)" '$s')
            confirm: $(jq -n --arg s "$confirm" '$s')
            cmd: $(jq -cn --arg s "$cmd" '["bash", "-xec", $s]')
YAML
}

echo ">> Writing the touchscreen language setting"
{
  cat "$SCRIPTS/$(basename "$SETTINGS").tpl"
  for ui in "$I18N"/locales/*.json; do
    option "$(basename "$ui" .json)" "$(jq -r .language_name "$ui")"
  done
} > "$SETTINGS"
