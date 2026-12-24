# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Firmware Config, for ai-assistant (plugins.d): its API (settings only, never
upgrades or actions, nor the settings for remote access, login or the assistant
itself) and extended2.cfg, the file it keeps the feature settings in."""

import re
import subprocess
from pathlib import Path

EXTENDED_CFG = "/home/lava/printer_data/config/extended/extended2.cfg"
EXTENDED_CONFIG_TOOL = "/usr/local/bin/extended-config.py"
# extended2.cfg sections the assistant must not touch: remote access and itself
EXTENDED_CFG_DENY = {"remote_access", "ai_assistant"}
# firmware-config settings the assistant must not change: remote access, login, itself
SETTING_DENY = ("ssh", "vpn", "cloud", "auth", "login", "security", "ai_assistant")


def register(ctx, extended_cfg=EXTENDED_CFG, tool=EXTENDED_CONFIG_TOOL):
    ToolError = ctx.ToolError

    def run(args):
        r = subprocess.run(args, capture_output=True, text=True, timeout=30)
        if r.returncode:
            raise ToolError((r.stderr or r.stdout).strip() or "failed")
        return r.stdout

    # ---- the Firmware Config API ---------------------------------------------------

    ctx.add_endpoint("GET", r"/firmware-config/api/.+", "firmware settings")
    ctx.add_endpoint("POST", r"/firmware-config/api/settings/.+", "change a firmware setting")
    ctx.deny_path("/firmware-config/api/upgrade/")
    ctx.deny_path("/firmware-config/api/action/")

    def protected(method, path, body):
        if path.startswith("/firmware-config/api/settings/"):
            key = path[len("/firmware-config/api/settings/"):].split("/")[0].lower()
            if any(d in key for d in SETTING_DENY):
                raise ToolError(f"Setting {key} cannot be changed by the assistant")
    ctx.check_request(protected)

    # ---- extended2.cfg -------------------------------------------------------------

    def get_extended_config():
        try:
            return Path(extended_cfg).read_text()
        except FileNotFoundError:
            raise ToolError("extended2.cfg not found")
    ctx.add_tool("get_extended_config", "read", "The firmware's extended2.cfg (feature settings).",
                 handler=get_extended_config)

    def set_extended_config(section, option, value):
        if section in EXTENDED_CFG_DENY:
            raise ToolError(f"[{section}] cannot be changed by the assistant")
        if not re.match(r"^[A-Za-z0-9_ .-]+$", section + option) or "\n" in value:
            raise ToolError("Invalid section/option/value")
        old = run([tool, "get", extended_cfg, section, option, "(unset)"]).strip()
        ctx.confirm(f"Change extended2.cfg [{section}] {option}: {old} -> {value}",
                    {"file": "extended2.cfg", "section": section, "option": option, "from": old, "to": value})
        run([tool, "add", extended_cfg, section, option, value])
        return (f"[{section}] {option} = {value}. Most settings apply after the matching service restarts "
                "or a reboot; tell the user.")
    ctx.add_tool("set_extended_config", "persistent", "Change a setting in extended2.cfg.",
                 {"section": {"type": "string", "description": "Section"},
                  "option": {"type": "string", "description": "Option"},
                  "value": {"type": "string", "description": "New value"}},
                 ["section", "option", "value"], set_extended_config)
