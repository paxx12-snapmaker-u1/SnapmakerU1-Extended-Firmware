#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# Firmware upgrades are only offered for images built by this project's own
# CI: the upgrade mirror publishes images of upstream build profiles only, so
# a fork or a local build would either be offered an unrelated upstream
# image or poll the mirror for a profile it never publishes. Any other build
# gets `/etc/FIRMWARE_UPGRADE_DISABLED`, which makes the `lmd` hook block the
# update check whatever `components.upgrade` says.
#
# `FIRMWARE_UPGRADE=1` forces upgrades on (e.g. to test the feature in a
# local build), `FIRMWARE_UPGRADE=0` forces them off.

UPSTREAM_REPOSITORY="paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware"

if [[ $# -ne 1 ]]; then
  echo "Usage: $0 <rootfs-dir>"
  exit 1
fi

set -eo pipefail

MARKER="$1/etc/FIRMWARE_UPGRADE_DISABLED"
rm -f "$MARKER"

case "${FIRMWARE_UPGRADE:-auto}" in
  1)
    echo ">> Firmware upgrades forced on (FIRMWARE_UPGRADE=1)."
    ;;
  0)
    echo ">> Firmware upgrades forced off (FIRMWARE_UPGRADE=0)."
    echo "Firmware upgrades were disabled at build time (FIRMWARE_UPGRADE=0)." > "$MARKER"
    ;;
  auto)
    if [[ "$GITHUB_REPOSITORY" == "$UPSTREAM_REPOSITORY" ]]; then
      echo ">> Building in $UPSTREAM_REPOSITORY, firmware upgrades enabled."
    else
      echo ">> Not building in $UPSTREAM_REPOSITORY (${GITHUB_REPOSITORY:-local build}), firmware upgrades disabled."
      echo "Firmware upgrades are only available for builds published by $UPSTREAM_REPOSITORY (this build: ${GITHUB_REPOSITORY:-local build})." > "$MARKER"
    fi
    ;;
  *)
    echo "Invalid FIRMWARE_UPGRADE='$FIRMWARE_UPGRADE', expected 0 or 1."
    exit 1
    ;;
esac
