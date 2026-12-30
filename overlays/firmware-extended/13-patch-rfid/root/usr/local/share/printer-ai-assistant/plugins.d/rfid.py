# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""RFID, for ai-assistant (plugins.d): the filament data of a channel, set through
the `/printer/filament_detect/set` endpoint this overlay adds."""

import json


def register(ctx):
    ToolError = ctx.ToolError
    ctx.add_endpoint("POST", r"/printer/filament_detect/set", "filament data of a channel")

    def set_filament_info(channel, info):
        channel = int(channel)
        if not 0 <= channel <= 3 or not isinstance(info, dict) or not info:
            raise ToolError("channel 0-3 and a non-empty info object")
        ctx.confirm(f"Update filament data for T{channel}: {json.dumps(info)}", {"channel": channel, "info": info})
        ctx.mr.post("/printer/filament_detect/set", {"channel": channel, "info": info})
        return f"T{channel} filament data updated"
    ctx.add_tool("set_filament_info", "persistent",
                 "Set the filament data of a channel (VENDOR, MAIN_TYPE, SUB_TYPE, RGB_1, HOTEND_MIN_TEMP, "
                 "HOTEND_MAX_TEMP, BED_TEMP, ...).",
                 {"channel": {"type": "integer", "minimum": 0, "maximum": 3},
                  "info": {"type": "object", "description": "Fields to set"}},
                 ["channel", "info"], set_filament_info)
