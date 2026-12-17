#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2025 @paxx12

set -eo pipefail

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

VERSION=8.24.0
FILENAME=curl-linux-aarch64-glibc-$VERSION.tar.xz
URL=https://github.com/stunnel/static-curl/releases/download/$VERSION/$FILENAME
BIN_SHA256=a99032612d623db0f88f59d317ccd3ecbb1c992cd57872fa4714e2b0b83bfb49

cache_file.sh "$CACHE_DIR/$FILENAME" "$URL" "$BIN_SHA256" "$BUILD_DIR/curl"

install -d "$ROOTFS_DIR/usr/local/bin"
install -m 755 "$BUILD_DIR/curl/curl" "$ROOTFS_DIR/usr/local/bin/curl"
