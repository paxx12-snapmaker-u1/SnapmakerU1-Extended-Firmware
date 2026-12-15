#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

set -eo pipefail

# Page translations for the pushraker settings page (optional, see
# 02-firmware-config/I18N.md). The page itself is pushraker's (@noon92): this only
# adds one <script src="i18n.js"> line plus the translation files next to the
# package's web/index.html. Without i18n.js the page is unchanged (English).
WEB=$(readlink "$ROOTFS_DIR/usr/local/share/pushraker/web")
test -n "$WEB"
test -e "$ROOTFS_DIR$WEB/index.html"

echo ">> Adding page translations to the pushraker settings page"
cp "$ROOTFS_DIR/usr/local/share/pushraker-i18n/i18n.js" "$ROOTFS_DIR$WEB/i18n.js"
mkdir -p "$ROOTFS_DIR$WEB/i18n"
cp "$ROOTFS_DIR"/usr/local/share/pushraker-i18n/i18n/*.json "$ROOTFS_DIR$WEB/i18n/"
grep -q 'src="i18n.js"' "$ROOTFS_DIR$WEB/index.html" || \
  sed -i '0,/<script/s//<script src="i18n.js"><\/script>\n<script/' "$ROOTFS_DIR$WEB/index.html"
grep -q 'src="i18n.js"' "$ROOTFS_DIR$WEB/index.html"
