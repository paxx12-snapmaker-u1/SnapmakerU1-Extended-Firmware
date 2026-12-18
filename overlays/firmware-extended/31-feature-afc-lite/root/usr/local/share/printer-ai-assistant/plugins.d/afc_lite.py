# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""AFC-Lite, for ai-assistant (plugins.d): its commands that move the toolhead, so
run_gcode warns when one runs during a print."""


def register(ctx):
    ctx.add_motion_commands("LANE_UNLOAD", "TOOL_UNLOAD")
