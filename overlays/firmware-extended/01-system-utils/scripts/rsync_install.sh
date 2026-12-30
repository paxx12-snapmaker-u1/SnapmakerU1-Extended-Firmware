#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2025 @paxx12

set -eo pipefail

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

# rsync 3.2.7, built from source for aarch64 against the OpenSSL 3 the
# firmware ships (see docs/design/rsync_openssl.md). The previously
# installed prebuilt CentOS 8 binary linked libcrypto.so.1.1 (OpenSSL
# 1.1) and could not start on the firmware at all (#632):
#   rsync: error while loading shared libraries: libcrypto.so.1.1:
#   cannot open shared object file: No such file or directory
VERSION=3.2.7
FILENAME=rsync-$VERSION.tar.gz
URL=https://download.samba.org/pub/rsync/src/$FILENAME
SRC_SHA256=4e7d9d3f6ed10878c58c5fb724a67dacf4b6aac7340b13e488fb2dc41346f2bb

cache_file.sh "$CACHE_DIR/$FILENAME" "$URL" "$SRC_SHA256" "$BUILD_DIR/rsync-src"

# The build image (.github/dev/Dockerfile) provides the aarch64 cross
# compiler and the arm64 OpenSSL 3 development files (libssl-dev:arm64)
# in the standard Debian multiarch layout. ARM64_SYSROOT_PREFIX lets a
# local build point at a staged copy of those files instead; it defaults
# to the system multiarch directories.
ARM64_SYSROOT_PREFIX="${ARM64_SYSROOT_PREFIX:-/usr}"
ARM64_INC="$ARM64_SYSROOT_PREFIX/include"
ARM64_LIB="$ARM64_SYSROOT_PREFIX/lib/aarch64-linux-gnu"

pushd "$BUILD_DIR/rsync-src/rsync-$VERSION" > /dev/null

# Explicitly disable every optional library the firmware does not ship
# (xxhash, zstd, lz4, ACLs, xattrs) so the build can never silently pick
# one up from the build host and link a library the target lacks. The
# old prebuilt binary linked none of them either (only libcrypto + libc).
# OpenSSL stays enabled: rsync uses it for its MD5/SHA1 checksums, and
# the firmware ships OpenSSL 3.2.1 (libcrypto.so.3).
# -rpath-link is needed at link time only: Debian's libcrypto.so.3 pulls
# in libz/libzstd, which live in the same multiarch directory. The
# resulting binary records no rpath and needs only libcrypto.so.3 itself
# at run time.
CC=aarch64-linux-gnu-gcc ./configure --host=aarch64-linux-gnu \
  --disable-xxhash --disable-zstd --disable-lz4 \
  --disable-acl-support --disable-xattr-support \
  CPPFLAGS="-I$ARM64_INC -I$ARM64_INC/aarch64-linux-gnu" \
  LDFLAGS="-L$ARM64_LIB -Wl,-rpath-link,$ARM64_LIB"

make -j"$(nproc)"
aarch64-linux-gnu-strip rsync

# Guard: the binary must link the OpenSSL 3 the firmware ships, never the
# OpenSSL 1.1 the old prebuilt binary required (#632). Fail the build
# rather than shipping a binary that cannot start.
if ! readelf -d rsync | grep -q "\[libcrypto\.so\.3\]"; then
  echo "[!] Built rsync does not link libcrypto.so.3 -- refusing to install."
  exit 1
fi
if readelf -d rsync | grep -q "\[libcrypto\.so\.1\.1\]"; then
  echo "[!] Built rsync still links libcrypto.so.1.1 -- refusing to install."
  exit 1
fi

popd > /dev/null

install -d "$ROOTFS_DIR/usr/local/bin"
install -m 755 "$BUILD_DIR/rsync-src/rsync-$VERSION/rsync" "$ROOTFS_DIR/usr/local/bin/rsync"
