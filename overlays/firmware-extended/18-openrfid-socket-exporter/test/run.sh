#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Runs test_openrfid_socket_exporter.py against the real pinned upstream
# OpenRFID source (the same SHA the 64-app-openrfid pre-script installs).
# Needs network (to clone OpenRFID) and python3 with jinja2, requests and
# cryptography (a throwaway venv is built if they are missing).
# No live printer is involved.

set -eo pipefail

TEST_DIR="$(dirname "$(realpath "$0")")"
REPO_ROOT="$(realpath "$TEST_DIR/../../../..")"
PRE_SCRIPT="$REPO_ROOT/overlays/firmware-extended/64-app-openrfid/pre-scripts/01-install-openrfid.sh"
GIT_SHA="$(grep '^GIT_SHA=' "$PRE_SCRIPT" | cut -d= -f2)"
GIT_URL="$(grep '^GIT_URL=' "$PRE_SCRIPT" | cut -d= -f2)"

if [[ -z "$GIT_SHA" ]] || [[ -z "$GIT_URL" ]]; then
  echo "Error: could not read OpenRFID GIT_URL/GIT_SHA from $PRE_SCRIPT" >&2
  exit 1
fi

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT

echo ">> Cloning OpenRFID $GIT_SHA..."
git init -q "$TMP/openrfid"
git -C "$TMP/openrfid" remote add origin "$GIT_URL"
if ! git -C "$TMP/openrfid" fetch -q --depth 1 origin "$GIT_SHA" 2>/dev/null; then
  git -C "$TMP/openrfid" fetch -q origin
fi
git -C "$TMP/openrfid" checkout -q "$GIT_SHA"

PYTHON=python3
if ! "$PYTHON" -c "import jinja2, requests, cryptography" 2>/dev/null; then
  echo ">> Building throwaway venv for test deps (jinja2, requests, cryptography)..."
  "$PYTHON" -m venv "$TMP/venv"
  "$TMP/venv/bin/pip" install -q jinja2 requests cryptography
  PYTHON="$TMP/venv/bin/python"
fi

export REPO_ROOT
export OPENRFID_SRC="$TMP/openrfid"
cd "$TEST_DIR"
exec "$PYTHON" -m unittest test_openrfid_socket_exporter -v
