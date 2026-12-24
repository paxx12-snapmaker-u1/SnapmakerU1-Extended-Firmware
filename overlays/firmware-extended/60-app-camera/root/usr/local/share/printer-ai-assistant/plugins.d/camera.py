# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Cameras, for ai-assistant (plugins.d): a snapshot of a camera that is off in
extended2.cfg is refused with the setting that turns it on."""

import configparser

EXTENDED_CFG = "/home/lava/printer_data/config/extended/extended2.cfg"


def setting(section, option, path=EXTENDED_CFG):
    parser = configparser.ConfigParser(strict=False, interpolation=None, allow_no_value=True)
    try:
        parser.read(path)
        return parser.get(section, option, fallback=None)
    except (configparser.Error, OSError):
        return None


def register(ctx, extended_cfg=EXTENDED_CFG):
    ToolError = ctx.ToolError

    def camera_on(camera):
        if (setting("camera", camera, extended_cfg) or "").strip().lower() == "none":
            label = "USB" if camera == "usb" else "Internal"
            raise ToolError(f"The {camera} camera is off ([camera] {camera}: none in extended2.cfg). The user can "
                            f"turn it on in Firmware Config: [{label} Camera](/firmware-config/#setting-camera-{camera}).")
    ctx.check_camera(camera_on)
