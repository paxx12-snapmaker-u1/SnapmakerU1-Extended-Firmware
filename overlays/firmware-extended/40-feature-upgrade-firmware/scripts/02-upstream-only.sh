#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Firmware upgrades are only offered for upstream release builds: the upgrade
# mirror publishes images of upstream build profiles only, so any other build
# would either be offered an unrelated upstream image or poll the mirror for a
# profile it never publishes. The release workflows set `FIRMWARE_SOURCE` to
# the repository they build in. Unless it is the upstream one, the image gets
# `/etc/FIRMWARE_UPGRADE_DISABLED`, which makes the `lmd` hook block the
# update check whatever `components.upgrade` says.

UPSTREAM_REPOSITORY="paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware"

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <rootfs-dir>"
  exit 1
fi

set -eo pipefail

MARKER="$1/etc/FIRMWARE_UPGRADE_DISABLED"
rm -f "$MARKER"

if [[ "$FIRMWARE_SOURCE" == "$UPSTREAM_REPOSITORY" ]]; then
  echo ">> Built from $UPSTREAM_REPOSITORY, firmware upgrades enabled."
else
  echo ">> Not built from $UPSTREAM_REPOSITORY (FIRMWARE_SOURCE=${FIRMWARE_SOURCE:-unset}), firmware upgrades disabled."
  echo "Firmware upgrades are only available for release builds of $UPSTREAM_REPOSITORY." > "$MARKER"
fi
