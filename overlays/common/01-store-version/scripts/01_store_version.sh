#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2025 @paxx12

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

ABBRV=$(git describe --abbrev --always)

mv "$ROOTFS_DIR/etc/FULLVERSION" "$ROOTFS_DIR/etc/BASE_VERSION"

if [[ "$GIT_VERSION" == *"-$ABBRV" ]]; then
  # 0.9.0-paxx12-1-gabcdef0
  echo "${GIT_VERSION#v}" > "$ROOTFS_DIR/etc/FULLVERSION"
  echo "${GIT_VERSION#v}" > "$ROOTFS_DIR/etc/BUILD_VERSION"
elif [[ -n "$GIT_VERSION" ]]; then
  # 0.9.0-paxx12-1-gabcdef0
  echo "${GIT_VERSION#v}" > "$ROOTFS_DIR/etc/FULLVERSION"
  echo "${GIT_VERSION#v}-${ABBRV}" > "$ROOTFS_DIR/etc/BUILD_VERSION"
else
  # <git-branch-name>-<abbr>
  GIT_BRANCH=$(git rev-parse --abbrev-ref HEAD)
  echo "${GIT_BRANCH}" > "$ROOTFS_DIR/etc/FULLVERSION"
  echo "${GIT_BRANCH}-${ABBRV}" > "$ROOTFS_DIR/etc/BUILD_VERSION"
fi

if [[ -n "$PROFILE" ]]; then
  echo "$PROFILE" > "$ROOTFS_DIR/etc/BUILD_PROFILE"
fi

# Repository of the release build, set by the release workflows
if [[ -n "$FIRMWARE_SOURCE_URL" ]]; then
  echo "$FIRMWARE_SOURCE_URL" > "$ROOTFS_DIR/etc/FIRMWARE_SOURCE_URL"
fi

# Upgrade mirror endpoint. Images without it have firmware upgrades disabled
if [[ -n "$FIRMWARE_UPGRADE_URL" ]]; then
  echo "$FIRMWARE_UPGRADE_URL" > "$ROOTFS_DIR/etc/FIRMWARE_UPGRADE_URL"
fi
