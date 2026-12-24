# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Remote Screen, for ai-assistant (plugins.d): a picture of the printer's
touchscreen, and taps on it, each confirmed by the user (or allowed for a chat)."""

import base64
import struct
import time
import urllib.error
import urllib.request

# Remote Screen (fb-http): the touchscreen as a PNG, and taps at its pixels
SCREEN_URL = "http://127.0.0.1:8092"
# How the U1's touchscreen works, for the model: sent with the tool and every picture
SCREEN_GUIDE = ("On the U1 touchscreen: the hexagon button opens the printer's settings, the menu button "
                "tunes the printer, and the indicator at the top left goes back.")
SCREEN_OFF = ("Remote Screen is off, so the touchscreen cannot be seen or tapped. The user can turn it on in "
              "Firmware Config: [Remote Screen](/firmware-config/#setting-remote-screen).")


def register(ctx, screen_url=SCREEN_URL):
    ToolError = ctx.ToolError

    def snapshot():
        """The touchscreen as PNG, and its size in pixels (the size taps are given in:
        Remote Screen scales them to the touch panel's own range)."""
        try:
            with urllib.request.urlopen(screen_url + "/snapshot", timeout=10) as r:
                png = r.read()
        except (urllib.error.URLError, OSError):
            raise ToolError(SCREEN_OFF)
        w, h = struct.unpack(">II", png[16:24]) if png[:8] == b"\x89PNG\r\n\x1a\n" else (0, 0)
        return png, w, h

    def screen(note=""):
        png, w, h = snapshot()
        return {"_mcp_content": [
            {"type": "image", "data": base64.b64encode(png).decode(), "mimeType": "image/png"},
            {"type": "text", "text": (note + " " if note else "") + f"The touchscreen at {time.strftime('%H:%M:%S')}, "
             f"{w}x{h} pixels; tap_touchscreen takes x and y in these pixels (0, 0 at the top left). " + SCREEN_GUIDE}]}

    def get_touchscreen():
        return screen()
    ctx.add_tool("get_touchscreen", "read",
                 "A picture of the printer's touchscreen (the printer screen, the display), as it shows now. "
                 "Look before tapping. " + SCREEN_GUIDE,
                 handler=get_touchscreen)

    def tap_touchscreen(x, y, label, reason):
        x, y = int(x), int(y)
        _, w, h = snapshot()  # the screen as it is now
        if not (w and h):
            raise ToolError("The touchscreen size is not known; call get_touchscreen first.")
        if not (0 <= x < w and 0 <= y < h):
            raise ToolError(f"({x}, {y}) is outside the touchscreen, which is {w}x{h} pixels: x 0-{w - 1}, "
                            f"y 0-{h - 1} from the top left of get_touchscreen's picture.")
        name = " ".join(str(label or "").split())[:80] or f"({x}, {y})"
        ctx.confirm(f"Tap \u201c{name}\u201d on the touchscreen?",
                    {"x": x, "y": y, "reason": str(reason or "")[:300], "allow": "screen"})
        req = urllib.request.Request(f"{screen_url}/touch?x={x}&y={y}", data=b"", method="POST")
        try:
            ctx.act(lambda: urllib.request.urlopen(req, timeout=10).read() and f"tapped ({x}, {y})")
        except (urllib.error.URLError, OSError):
            raise ToolError(SCREEN_OFF)
        time.sleep(1.2)  # the screen reacts
        return screen(f"Tapped \u201c{name}\u201d at ({x}, {y}).")
    ctx.add_tool("tap_touchscreen", "confirm",
                 "Tap the printer's touchscreen at a point of its picture (get_touchscreen), for what the web "
                 "interface cannot do. The user confirms each tap unless they allowed taps for this chat. "
                 "Returns the screen after the tap. " + SCREEN_GUIDE,
                 {"x": {"type": "integer", "description": "Pixels from the left of the picture"},
                  "y": {"type": "integer", "description": "Pixels from the top of the picture"},
                  "label": {"type": "string", "description": "What is there, e.g. the button's text; shown to the user"},
                  "reason": {"type": "string", "description": "Why; shown to the user"}},
                 ["x", "y", "label", "reason"], tap_touchscreen)
