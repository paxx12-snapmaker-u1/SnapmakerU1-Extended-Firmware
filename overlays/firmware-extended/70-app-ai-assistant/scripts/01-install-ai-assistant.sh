#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

if [[ -z "$CREATE_FIRMWARE" ]]; then
  echo "Error: This script should be run within the create_firmware.sh environment."
  exit 1
fi

set -eo pipefail

# The firmware's user guides become the "Optional" part of the assistant's
# llms.txt, so it answers from this firmware's documentation.
SHARE="$ROOTFS_DIR/usr/local/share/printer-ai-assistant"
echo ">> Copying firmware docs into the AI assistant's llms/firmware/"
rm -rf "$SHARE/llms/firmware"
mkdir -p "$SHARE/llms/firmware"
cp "$ROOT_DIR"/docs/*.md "$SHARE/llms/firmware/"

# The U1 prompt (--prompt) and plugin; the daemon does not start without the prompt.
test -s "$SHARE/llms/prompt.md"
test -s "$SHARE/plugins.d/u1.py"

# Fail the build if the daemon does not start with the image's Python: --help parses
# the command line after every module is imported.
chroot_firmware.sh "$ROOTFS_DIR" /bin/sh -c \
  'PYTHONPATH=/usr/local/share/ai-assistant python3 -c "import ai_assistant.server, ai_assistant.plugins" &&
   python3 -c "import ast, sys; [ast.parse(open(f).read(), f) for f in sys.argv[1:]]" \
     /usr/local/share/printer-ai-assistant/plugins.d/*.py &&
   /usr/local/bin/ai-assistant --help >/dev/null'
