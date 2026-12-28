#!/usr/bin/env bash
set -eo pipefail

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

STORE=/oem/printer_data/dropbear

# Host keys: /etc/dropbear is a symlink to /var/run/dropbear (tmpfs) in the stock image.
ln -sfn "$STORE" "$ROOTFS_DIR/etc/dropbear"

# Authorized keys: symlink to the per-user store files on the /oem partition.
install -d -m 700 -o 0 -g 0 "$ROOTFS_DIR/root/.ssh"
ln -sfn "$STORE/authorized_keys_root" "$ROOTFS_DIR/root/.ssh/authorized_keys"
chown -h 0:0 "$ROOTFS_DIR/root/.ssh/authorized_keys"

install -d -m 700 -o 1000 -g 1000 "$ROOTFS_DIR/home/lava/.ssh"
ln -sfn "$STORE/authorized_keys_lava" "$ROOTFS_DIR/home/lava/.ssh/authorized_keys"
chown -h 1000:1000 "$ROOTFS_DIR/home/lava/.ssh/authorized_keys"
