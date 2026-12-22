#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Test the rsync binary installed by overlays/firmware-extended/
# 01-system-utils/scripts/rsync_install.sh against a stock firmware
# rootfs, without a printer.
#
# Usage:
#   test_rsync.sh <stock-rootfs-dir> <rsync-binary> [old-rsync-binary]
#
#   <stock-rootfs-dir>  extracted stock rootfs (see
#                       scripts/extract_squashfs.sh), used as the
#                       qemu sysroot -- its libraries are exactly the
#                       ones the binary gets on the printer.
#   <rsync-binary>      the aarch64 rsync binary to test.
#   [old-rsync-binary]  optional: the previous binary. When given, the
#                       test also runs it as a negative control and
#                       requires it to fail with the #632 error
#                       (libcrypto.so.1.1 missing), proving the harness
#                       catches the bug this fix addresses.
#
# Requires: qemu-aarch64, readelf, sha256sum.
set -eu

ROOTFS="$1"
RSYNC_BIN="$2"
OLD_BIN="${3:-}"

fail() { echo "FAIL: $1"; exit 1; }
pass() { echo "PASS: $1"; }

command -v qemu-aarch64 >/dev/null || fail "qemu-aarch64 not found"
command -v readelf >/dev/null || fail "readelf not found"
[[ -d "$ROOTFS/lib64" ]] || fail "stock rootfs not found at $ROOTFS"
[[ -f "$RSYNC_BIN" ]] || fail "rsync binary not found at $RSYNC_BIN"

# 1. The binary must be an aarch64 ELF executable.
file "$RSYNC_BIN" | grep -q "ARM aarch64" || fail "binary is not aarch64: $(file "$RSYNC_BIN")"
pass "binary is aarch64"

# 2. Linkage: OpenSSL 3 (what the firmware ships), never OpenSSL 1.1 (#632).
readelf -d "$RSYNC_BIN" | grep -q "libcrypto.so.3" \
  || fail "binary does not link libcrypto.so.3"
readelf -d "$RSYNC_BIN" | grep -q "libcrypto.so.1.1" \
  && fail "binary still links libcrypto.so.1.1 (#632)"
pass "links libcrypto.so.3, not libcrypto.so.1.1"

# 3. Every versioned symbol the binary needs must exist in the stock
#    rootfs libraries (glibc <= what the firmware ships, OpenSSL 3.0.0).
for ver in $(readelf -V "$RSYNC_BIN" | grep -oE "GLIBC_[0-9]+\.[0-9]+" | sort -Vu); do
  strings "$ROOTFS/lib64/libc.so.6" | grep -qx "$ver" \
    || fail "stock libc.so.6 has no $ver (binary needs it)"
done
for ver in $(readelf -V "$RSYNC_BIN" | grep -oE "OPENSSL_[0-9]+\.[0-9]+\.[0-9]+" | sort -Vu); do
  strings "$ROOTFS/lib64/libcrypto.so.3" | grep -qx "$ver" \
    || fail "stock libcrypto.so.3 has no $ver (binary needs it)"
done
pass "all GLIBC/OPENSSL version requirements are met by the stock rootfs"

# 4. The binary must start under qemu with the stock rootfs as sysroot
#    and report openssl-backed crypto.
VERSION_OUT="$(qemu-aarch64 -L "$ROOTFS" "$RSYNC_BIN" --version 2>&1)" \
  || fail "rsync --version failed under qemu with the stock rootfs: $VERSION_OUT"
echo "$VERSION_OUT" | grep -q "openssl-crypto" \
  || fail "rsync --version shows no openssl-crypto support"
pass "rsync --version runs under qemu with openssl-crypto"

# 5. Functional sync: copy a tree with --checksum (exercises the OpenSSL
#    MD5 path), verify contents, symlink, and a clean second run.
WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
mkdir -p "$WORK/src/sub" "$WORK/dst"
printf 'hello rsync\n' > "$WORK/src/a.txt"
head -c 100000 /dev/urandom > "$WORK/src/blob.bin"
printf 'nested\n' > "$WORK/src/sub/b.txt"
ln -s a.txt "$WORK/src/link.txt"

qemu-aarch64 -L "$ROOTFS" "$RSYNC_BIN" -a --checksum "$WORK/src/" "$WORK/dst/" \
  || fail "rsync -a --checksum failed"
diff -r "$WORK/src" "$WORK/dst" --exclude=link.txt >/dev/null \
  || fail "synced tree differs from source"
[[ -L "$WORK/dst/link.txt" ]] || fail "symlink was not preserved"
[[ "$(sha256sum "$WORK/src/blob.bin" | cut -d' ' -f1)" == \
   "$(sha256sum "$WORK/dst/blob.bin" | cut -d' ' -f1)" ]] \
  || fail "blob.bin checksum mismatch after sync"
qemu-aarch64 -L "$ROOTFS" "$RSYNC_BIN" -a --checksum "$WORK/src/" "$WORK/dst/" \
  || fail "second rsync run failed"
pass "functional sync with --checksum works (contents, symlink, rerun)"

# 6. Negative control: the old binary must fail with the #632 error in
#    this same harness, proving the harness catches the bug.
if [[ -n "$OLD_BIN" ]]; then
  [[ -f "$OLD_BIN" ]] || fail "old rsync binary not found at $OLD_BIN"
  set +e
  OLD_OUT="$(qemu-aarch64 -L "$ROOTFS" "$OLD_BIN" --version 2>&1)"
  OLD_STATUS=$?
  set -e
  [[ $OLD_STATUS -ne 0 ]] || fail "negative control: old binary unexpectedly ran"
  echo "$OLD_OUT" | grep -q "libcrypto.so.1.1" \
    || fail "negative control: old binary failed, but not with the #632 error: $OLD_OUT"
  pass "negative control: old binary fails with libcrypto.so.1.1 error"
fi

echo "OK: all rsync tests passed"
