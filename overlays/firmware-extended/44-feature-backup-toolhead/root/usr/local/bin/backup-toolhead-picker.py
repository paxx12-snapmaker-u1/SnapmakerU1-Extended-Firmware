#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
"""Toolhead picker drawn over the stock touchscreen GUI.

Reads a request from stdin and prints the choice per toolhead (a list of four),
or "pause". The numbers in the circles are toolhead numbers, the colours are
the loaded filaments. The text follows the language of the touchscreen.
In "switch" and "manual" mode it only shows the change in progress, until it
is tapped or terminated. The stock GUI process is stopped while the picker is
open, so it does not draw over it, and continues afterwards. No GUI file is
changed.
"""
import fcntl
import json
import mmap
import os
import signal
import struct
import sys
import time
import urllib.request

from PIL import Image, ImageDraw, ImageFont

W, H, SCALE = 480, 320, 2  # drawn at double size and reduced for smooth edges
FB = os.environ.get("PICKER_FB", "/dev/fb0")
TOUCH = os.environ.get("PICKER_TOUCH", "/dev/input/event0")
MOONRAKER = os.environ.get("MOONRAKER_URL", "http://127.0.0.1:7125")
EVIOCGRAB = 0x40044590
BACKGROUND, WHITE, DARK = (16, 18, 21), (255, 255, 255), (20, 22, 25)
GREY, RED, BLUE, BUTTON = (140, 149, 159), (214, 48, 49), (24, 82, 255), (52, 58, 65)
HINT = (190, 197, 204)
GUI_CONFIG = os.environ.get("GUI_CONFIG", "/home/lava/printer_data/config/gui_config.json")
TEXTS = os.environ.get("PICKER_TEXTS", "/usr/local/share/backup-toolhead/texts.json")
FONT_DIR = os.environ.get("PICKER_FONTS", "/home/lava/resource/font")
FONTS = {"zh": "HarmonyOS_Sans_SC_Regular.ttf", "ja": "HarmonyOS_Sans_SC_Regular.ttf",
         "ko": "NanumGothic-Regular.ttf", "he": "NotoSansHebrew-Regular.ttf"}
LATIN = "Roboto-Medium.ttf"
LEFT, FIRST, STEP, TOP = 64, 230, 92, 58


def load_texts():
    """The texts in the touchscreen language (e.g. "zh-CN", "de-DE"), else in English."""
    with open(TEXTS, encoding="utf-8") as f:
        texts = json.load(f)
    try:
        with open(GUI_CONFIG, encoding="utf-8") as f:
            language = str(json.load(f)["system"]["language"])
    except (OSError, ValueError, KeyError, TypeError):
        language = "en"
    for code in (language, language[:2]):
        if code in texts:
            return code[:2], texts[code]
    return "en", texts["en"]


def load_font(name, size):
    try:
        return ImageFont.truetype(os.path.join(FONT_DIR, name), size)
    except OSError:
        return ImageFont.load_default(size)


class Picker:
    def __init__(self, request):
        self.mode, self.rows, self.seconds = request["mode"], request["rows"], request["seconds"]
        self.colors = [tuple(int(c[i:i + 2], 16) for i in (0, 2, 4)) for c in request["colors"]]
        self.language, self.texts = load_texts()
        self.height = ((262 if self.mode == "stopped" else 306) - TOP) // len(self.rows)
        self.radius = min(38, self.height // 2 - 10)

    def say(self, key):
        row = self.rows[0]
        value = self.texts[key].format(a=row["tool"] + 1, b=row["options"][0] + 1)
        return value[::-1] if self.language == "he" else value  # right to left, the numbers have one digit

    def header(self):
        if self.mode == "switch":
            return "stopped", "switch_hint"
        key = "several" if self.mode == "start" and len(self.rows) > 1 else self.mode
        return key, key + "_hint"

    def circles(self):
        for n, row in enumerate(self.rows):
            y = TOP + self.height * n + self.height // 2
            for i, tool in enumerate(row["options"]):
                yield FIRST + STEP * i, y, row, tool

    def render(self, left):
        image = Image.new("RGB", (W * SCALE, H * SCALE), BACKGROUND)
        draw = ImageDraw.Draw(image)

        def circle(x, y, r, color):
            draw.ellipse([(x - r) * SCALE, (y - r) * SCALE, (x + r) * SCALE, (y + r) * SCALE], fill=color)

        def line(points, color, width):
            draw.line([(x * SCALE, y * SCALE) for x, y in points], fill=color, width=width * SCALE, joint="curve")

        def text(x, y, value, size, color, name=LATIN):
            font = load_font(name, size * SCALE)
            while size > 10 and draw.textlength(value, font=font) > (W - 16) * SCALE:
                size -= 1
                font = load_font(name, size * SCALE)
            draw.text((x * SCALE, y * SCALE), value, fill=color, font=font, anchor="mm")

        def toolhead(x, y, tool, radius=self.radius):
            color = self.colors[tool]
            circle(x, y, radius, GREY)
            circle(x, y, radius - 2, color)
            light = color[0] * 0.3 + color[1] * 0.59 + color[2] * 0.11 > 140
            text(x, y, str(tool + 1), 24, DARK if light else WHITE)

        def alert(x, y, radius):
            circle(x, y, radius, RED)
            text(x, y, "!", max(16, radius + 5), WHITE)

        font = FONTS.get(self.language, LATIN)
        title, hint = self.header()
        text(240, 19, self.say(title), 22, WHITE, font)
        text(240, 44, self.say(hint), 16, HINT, font)
        r = self.radius
        if self.mode in ("switch", "manual"):
            y = 185
            toolhead(130, y, self.rows[0]["tool"], 52)
            toolhead(350, y, self.rows[0]["options"][0], 52)
            line([(206, y), (274, y)], WHITE, 4)
            line([(259, y - 15), (274, y), (259, y + 15)], WHITE, 4)
            if self.mode == "switch":
                alert(168, y - 38, 15)
            return image.resize((W, H), Image.LANCZOS).convert("RGBA").tobytes("raw", "BGRA")
        for n, row in enumerate(self.rows):
            y = TOP + self.height * n + self.height // 2
            toolhead(LEFT, y, row["tool"])
            if self.mode == "stopped":
                alert(LEFT + r * 3 // 4, y - r * 3 // 4, max(9, r // 3))
            line([(128, y), (160, y)], GREY, 3)
            line([(149, y - 11), (160, y), (149, y + 11)], GREY, 3)
        for x, y, row, tool in self.circles():
            if row["selected"] == tool:
                circle(x, y, r + 7, WHITE)
                circle(x, y, r + 3, BACKGROUND)
            toolhead(x, y, tool)
            if row["selected"] == tool:
                a, b, q = x + r * 3 // 4, y + r * 3 // 4, max(10, r // 3)
                circle(a, b, q + 2, WHITE)
                circle(a, b, q, BLUE)
                line([(a - q // 2, b), (a - q // 8, b + q // 2), (a + q // 2, b - q // 2)], WHITE, 3)
        if self.mode == "stopped":
            draw.rounded_rectangle([130 * SCALE, 270 * SCALE, 350 * SCALE, 308 * SCALE], 12 * SCALE, fill=BUTTON)
            text(240, 289, self.say("stay"), 18, WHITE, font)
        else:
            draw.rectangle([12 * SCALE, 312 * SCALE, (12 + int(456 * left)) * SCALE, 315 * SCALE], fill=GREY)
        return image.resize((W, H), Image.LANCZOS).convert("RGBA").tobytes("raw", "BGRA")

    def tapped(self, x, y):
        if self.mode == "stopped" and y >= 264 and 115 <= x < 365:
            return "pause"
        near = [((x - a) ** 2 + (y - b) ** 2, n) for n, (a, b, _, _) in enumerate(self.circles())
                if abs(x - a) <= STEP // 2 and abs(y - b) <= max(self.radius + 5, 34)]
        return list(self.circles())[min(near)[1]][2:] if near else None

    def choices(self):
        result = [None] * 4
        for row in self.rows:
            result[row["tool"]] = row["selected"]
        return result


def gui_processes():
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            with open("/proc/%s/cmdline" % pid) as f:
                if os.path.basename(f.read().split("\0")[0]) == "gui":
                    yield int(pid)
        except OSError:
            pass


def print_state():
    try:
        with urllib.request.urlopen(MOONRAKER + "/printer/objects/query?print_stats=state", timeout=2) as reply:
            return json.load(reply)["result"]["status"]["print_stats"]["state"]
    except (OSError, ValueError, KeyError):
        return None


def drain(touch):
    try:
        while os.read(touch, 24 * 64):
            pass
    except BlockingIOError:
        pass


def touch_start(touch):
    """Last finger position: the kernel does not repeat a coordinate that did not change."""
    position = [0, 0]
    for i, axis in enumerate((0x35, 0x36)):
        try:
            slots = bytearray(struct.pack("I16i", axis, *[-1] * 16))
            fcntl.ioctl(touch, 0x80000000 | len(slots) << 16 | 0x450a, slots)
            position[i] = max(0, struct.unpack_from("i", slots, 4)[0])
        except OSError:
            pass
    return position


def taps(touch, position):
    """Yields where a finger went down. `position` keeps the last coordinates."""
    try:
        data = os.read(touch, 24 * 256)
    except BlockingIOError:
        return
    down = False
    for offset in range(0, len(data) - 23, 24):
        _, _, kind, code, value = struct.unpack_from("<qqHHi", data, offset)
        if kind == 3 and code in (0x35, 0x36):
            position[code - 0x35] = value
        elif kind == 1 and code in (0x14a, 0x110) and value == 1:
            down = True
        elif kind == 0 and code == 0 and down:
            down = False
            yield tuple(position)


def show(picker, screen, touch):
    before = screen[:]
    notice = picker.mode in ("switch", "manual")
    expected = "printing" if picker.mode == "start" else "paused"
    position = touch_start(touch)
    drain(touch)
    fcntl.ioctl(touch, EVIOCGRAB, 1)
    try:
        opened = checked = time.monotonic()
        end, close, drawn, answered = opened + picker.seconds, None, None, set()
        while True:
            now = time.monotonic()
            if now >= (close or end):
                return picker.choices()
            if now - checked > 3 and not notice:
                checked = now
                if print_state() not in (expected, None):
                    return picker.choices()
            left = min(picker.seconds, int(end - now) + 1) / picker.seconds
            wanted = (left, [row["selected"] for row in picker.rows])
            if wanted != drawn:
                screen[:] = picker.render(left)
                drawn = wanted
            for x, y in taps(touch, position):
                if notice:
                    return None
                hit = picker.tapped(x, y) if now - opened > 0.4 else None
                if hit == "pause":
                    return "pause"
                if hit:
                    row, tool = hit
                    row["selected"] = tool
                    answered.add(row["tool"])
                    if picker.mode == "start":
                        end = max(end, time.monotonic() + 20)
                    if len(answered) == len(picker.rows):
                        close = time.monotonic() + 1.6  # another tap still corrects the choice
            time.sleep(0.02)
    finally:
        screen[:] = before
        time.sleep(0.15)
        drain(touch)
        fcntl.ioctl(touch, EVIOCGRAB, 0)


def main():
    request = json.load(sys.stdin)
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    gui = list(gui_processes())
    if not gui:
        sys.exit("the stock GUI is not running")
    touch = os.open(TOUCH, os.O_RDONLY | os.O_NONBLOCK)
    fb = os.open(FB, os.O_RDWR)
    screen = mmap.mmap(fb, W * H * 4)
    try:
        for pid in gui:
            os.kill(pid, signal.SIGSTOP)
        time.sleep(0.15)
        result = show(Picker(request), screen, touch)
    finally:
        for pid in gui:
            os.kill(pid, signal.SIGCONT)
    print(json.dumps(result))


if __name__ == "__main__":
    main()
