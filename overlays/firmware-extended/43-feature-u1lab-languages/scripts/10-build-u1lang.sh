#!/usr/bin/env bash
# U1LAB - compiles the menu library into the rootfs and fixes permissions. Called as: 10-build-u1lang.sh <rootfs>
set -eo pipefail
ROOTFS="$1"; D="$(cd "$(dirname "$0")/.." && pwd)"
CC="${CC:-}"; if [ -z "$CC" ]; then if [ "$(uname -m)" = aarch64 ]; then CC=gcc; else CC=aarch64-linux-gnu-gcc; fi; fi
mkdir -p "$ROOTFS/usr/local/lib"
"$CC" -shared -fPIC -O2 -Wall -Wextra -Wno-unused-function -fno-stack-protector -U_FORTIFY_SOURCE -D_FORTIFY_SOURCE=0 -I"$D/src" "$D/src/u1lang.c" -o "$ROOTFS/usr/local/lib/u1lang.so"
# build id: after a new firmware the watchdog flags from an older build are ignored
ID=$(cat "$ROOTFS/usr/local/lib/u1lang.so" "$ROOTFS/etc/hooks/lmd.d/40-u1-jezyki.sh" "$ROOTFS/usr/local/bin/u1-pakiet" "$ROOTFS/usr/local/bin/u1-jezyki" \
  "$ROOTFS/usr/local/bin/u1-strona-jezyki" "$ROOTFS/usr/local/bin/sprawdz_jezyk.py" | md5sum | cut -c1-12)
sed -i "s/@ID@/$ID/" "$ROOTFS/etc/hooks/lmd.d/40-u1-jezyki.sh"
chmod 755 "$ROOTFS/usr/local/lib/u1lang.so" "$ROOTFS/usr/local/bin/u1-pakiet" "$ROOTFS/usr/local/bin/u1-jezyki" "$ROOTFS/usr/local/bin/u1-strona-jezyki"
F="$ROOTFS/usr/local/share/firmware-config"
chmod 644 "$ROOTFS/etc/hooks/lmd.d/40-u1-jezyki.sh" "$ROOTFS/usr/local/bin/sprawdz_jezyk.py" "$F/functions/31_u1lab_languages.yaml" "$F/html/u1lab-jezyki.js"
[ "$(md5sum "$ROOTFS/usr/bin/gui" | cut -c1-32)" = a9d14b16073a4f57cb0b727c85af82d0 ] || echo "!! U1LAB: gui is not 2.1.2.159 - the add-on will do nothing on this build"
