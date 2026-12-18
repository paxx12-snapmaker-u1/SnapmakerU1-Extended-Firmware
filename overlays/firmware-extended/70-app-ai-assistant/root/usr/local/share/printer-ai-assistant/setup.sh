#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Firmware Config > Integrations > Ask AI. Run as root by firmware-config.
#
#   setup.sh none                          disable (keeps sign-ins and chats)
#   setup.sh enabled                       enable; the model provider is connected in the panel
#   setup.sh api                           enable with the model API LLM_URL, LLM_KEY ("-" for none)
#                                          and LLM_MODEL (environment)
#   setup.sh wipe                          disable, sign out, delete API keys and chats

set -eo pipefail

EXTENDED_CFG="/home/lava/printer_data/config/extended/extended2.cfg"
STATE_DIR="/home/lava/printer_data/ai-assistant"
CFG=/usr/local/bin/extended-config.py
SERVICE=/etc/init.d/S99ai-assistant

set_cfg() { "$CFG" add "$EXTENDED_CFG" ai_assistant "$1" "$2"; }

fix_owner() { mkdir -p "$STATE_DIR"; chown -R lava:lava "$STATE_DIR"; chmod 700 "$STATE_DIR"; }

enable() {
    set_cfg mode "$1"
    fix_owner
    "$SERVICE" restart
    echo
    echo "AI assistant enabled. Reload the web page and click \"Ask AI\"."
}

case "$1" in
    none)
        set_cfg mode none
        "$SERVICE" stop || true
        echo "AI assistant disabled. Sign-ins and chats are kept; use \"Remove AI Assistant data\" to delete them."
        ;;
    enabled)
        enable enabled
        echo "Connect a model provider in the Ask AI panel (the gear button)."
        ;;
    api)
        if [ -z "$LLM_URL" ] || [ -z "$LLM_MODEL" ]; then
            echo "ERROR: Enter the API URL and the model."
            exit 1
        fi
        case "$LLM_URL" in
            http://*|https://*) ;;
            *) echo "ERROR: The API URL must start with http:// or https://"; exit 1 ;;
        esac
        set_cfg llm_url "${LLM_URL%/}"
        set_cfg llm_key "${LLM_KEY:--}"
        set_cfg llm_model "$LLM_MODEL"
        enable api
        echo "The chat uses ${LLM_URL%/} with $LLM_MODEL. The key is stored in extended2.cfg."
        ;;
    wipe)
        set_cfg mode none
        set_cfg llm_key ""
        "$SERVICE" stop || true
        rm -rf "$STATE_DIR"
        echo "Removed sign-ins, API keys, chats and images."
        ;;
    *)
        echo "Usage: $0 none|enabled|api|wipe"
        exit 1
        ;;
esac
