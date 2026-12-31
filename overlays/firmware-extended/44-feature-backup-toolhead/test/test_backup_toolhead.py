#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
"""Runs backup-toolhead.py against a fake Moonraker that follows the stock auto-refill rules.

python3 test_backup_toolhead.py
"""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import unquote

TEXTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../root/usr/local/share/backup-toolhead/texts.json")
DAEMON = os.path.join(os.path.dirname(os.path.abspath(__file__)), "../root/usr/local/bin/backup-toolhead.py")
YELLOW, WHITE, RED, BLACK = "F4C032", "E2DEDB", "D32F2F", "080A0D"


class Printer:
    def __init__(self, colors, vendors=("Snapmaker",) * 4, types=("PLA",) * 4):
        self.lock = threading.RLock()
        self.state, self.tool, self.error = "standby", 3, {}
        self.colors, self.vendors, self.types = list(colors), list(vendors), list(types)
        self.exist, self.sensor = [True] * 4, [True] * 4

    def status(self):
        with self.lock:
            config = {
                "extruders_used": [t == self.tool for t in range(4)], "auto_replenish_filament": True,
                "replenish_ignore_color": False, "filament_exist": list(self.exist),
                "filament_vendor": list(self.vendors), "filament_type": list(self.types),
                "filament_sub_type": ["Basic"] * 4, "filament_soft": [False] * 4,
                "filament_color_rgba": [c + "FF" for c in self.colors], "filament_spool_id": [0] * 4,
                "filament_color_multi": [{"colors": [c], "mode": 0, "alpha": 255} for c in self.colors]}
            status = {"print_stats": {"state": self.state, "exception": dict(self.error)},
                      "pause_resume": {"is_paused": self.state == "paused"},
                      "machine_state_manager": {"action_code": 0}, "print_task_config": config,
                      "toolhead": {"extruder": "extruder%s" % (self.tool or "")}}
            for t in range(4):
                status["extruder%s" % (t or "")] = {"nozzle_diameter": 0.4}
            return status

    def gcode(self, script):
        with self.lock:
            name, *rest = script.split()
            args = dict(a.split("=", 1) for a in rest if "=" in a)
            if name == "SET_PRINT_FILAMENT_CONFIG":
                t = int(args["CONFIG_EXTRUDER"])
                self.colors[t] = args["COLORS"]
                self.vendors[t], self.types[t] = args["VENDOR"].strip('"'), args["FILAMENT_TYPE"].strip('"')
            elif name == "SET_FILAMENT_SENSOR":
                self.sensor[int(args["SENSOR"][1])] = args["ENABLE"] == "1"
            elif name == "INNER_AUTO_REPLENISH_FILAMENT":
                t = int(args["EXTRUDER"])
                if self.sensor[t] and self.exist[t]:
                    return
                spool = (self.colors[t], self.vendors[t], self.types[t])
                for i in range(4):
                    if i != t and self.exist[i] and (self.colors[i], self.vendors[i], self.types[i]) == spool:
                        self.tool, self.state, self.error = i, "printing", {}
                        return


class Handler(BaseHTTPRequestHandler):
    def reply(self, result):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(json.dumps({"result": result}).encode())

    def do_GET(self):
        self.reply({"status": self.server.printer.status()})

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        if "INNER_AUTO_REPLENISH_FILAMENT" in body["script"]:
            time.sleep(0.8)  # the switch takes a while
        self.server.printer.gcode(unquote(body["script"]))
        self.reply("ok")

    def log_message(self, *_):
        pass


class BackupToolheadTest(unittest.TestCase):
    def start(self, printer, mode="auto", picks=()):
        """`picks`: what the picker returns, in order."""
        self.printer = printer
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        server = HTTPServer(("127.0.0.1", 0), Handler)
        server.printer = printer
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.picks = os.path.join(self.dir.name, "picks")
        with open(self.picks, "w") as f:
            f.writelines(json.dumps(p) + "\n" for p in picks)
        picker = os.path.join(self.dir.name, "picker.py")
        with open(picker, "w") as f:
            f.write("import json, sys, time\nrequest = json.load(sys.stdin)\n"
                    "if request['mode'] in ('switch', 'manual'):\n"
                    "    row = request['rows'][0]\n"
                    "    print(request['mode'], row['tool'], row['options'][0], file=open(%r, 'a'), flush=True)\n"
                    "    time.sleep(60)\n"
                    "lines = open(%r).readlines()\nopen(%r, 'w').writelines(lines[1:])\nprint(lines[0])\n"
                    % (self.picks + ".shown", self.picks, self.picks))
        self.restore = os.path.join(self.dir.name, "restore.json")
        env = dict(os.environ, MOONRAKER_URL="http://127.0.0.1:%d" % server.server_port, BACKUP_TOOLHEAD_POLL="0.05",
                   BACKUP_TOOLHEAD_PICKER=picker, BACKUP_TOOLHEAD_RESTORE=self.restore)
        self.daemon = subprocess.Popen([sys.executable, DAEMON, mode], env=env, stdout=subprocess.DEVNULL)
        self.addCleanup(self.daemon.wait)
        self.addCleanup(self.daemon.terminate)
        time.sleep(0.6)
        self.change(state="printing")

    def change(self, **values):
        with self.printer.lock:
            for key, value in values.items():
                setattr(self.printer, key, value)
        time.sleep(0.5)

    def stop_spool(self, code=38):
        self.change(state="paused", error={"id": 523, "index": self.printer.tool, "code": code})

    def check(self, tool, state="printing"):
        end = time.monotonic() + 5
        while time.monotonic() < end and (self.printer.tool, self.printer.state) != (tool, state):
            time.sleep(0.05)
        time.sleep(0.3)
        self.assertEqual((self.printer.tool, self.printer.state), (tool, state))
        self.assertTrue(all(self.printer.sensor))
        self.assertFalse(os.path.exists(self.restore))

    def shown(self):
        """The changes shown on the screen: mode, old and new toolhead."""
        try:
            with open(self.picks + ".shown") as f:
                return f.read().split("\n")[:-1]
        except FileNotFoundError:
            return []

    def picks_left(self):
        with open(self.picks) as f:
            return len(f.readlines())

    def test_auto_takes_the_identical_spool(self):
        self.start(Printer([YELLOW, BLACK, RED, BLACK]))
        self.stop_spool()
        self.check(1)

    def test_auto_stays_paused_without_a_match(self):
        self.start(Printer([YELLOW, WHITE, RED, BLACK]))
        self.stop_spool()
        self.check(3, "paused")

    def test_screen_choice_of_another_color_and_brand(self):
        colors, vendors = [YELLOW, WHITE, RED, BLACK], ["Snapmaker", "Snapmaker", "Generic", "Snapmaker"]
        self.start(Printer(colors, vendors), "screen", [[None, None, None, 2]])
        self.stop_spool()
        self.check(2)
        self.assertEqual((self.printer.colors, self.printer.vendors), (colors, vendors))

    def test_lower_numbered_twin_of_the_choice_is_not_taken(self):
        colors = [RED, WHITE, RED, BLACK]
        self.start(Printer(colors), "screen", [[None, None, None, 2]])
        self.stop_spool()
        self.check(2)
        self.assertEqual(self.printer.colors, colors)

    def test_new_toolhead_inherits_the_backup(self):
        colors = [YELLOW, WHITE, RED, BLACK]
        self.start(Printer(colors), "screen", [[None, None, None, 0], [None, None, None, 1]])
        self.change(state="paused")
        self.check(1)
        self.stop_spool()
        self.check(0)
        self.assertEqual((self.printer.colors, self.picks_left()), (colors, 0))
        self.assertEqual(self.shown(), ["manual 3 1", "switch 1 0"])

    def test_auto_shows_nothing(self):
        self.start(Printer([YELLOW, BLACK, RED, BLACK]))
        self.stop_spool()
        self.check(1)
        self.assertEqual(self.shown(), [])

    def test_texts_are_complete(self):
        with open(TEXTS, encoding="utf-8") as f:
            texts = json.load(f)
        for language, text in texts.items():
            with self.subTest(language):
                self.assertEqual(text.keys(), texts["en"].keys())
                for key, value in text.items():
                    self.assertEqual({n for n in "ab" if "{%s}" % n in value},
                                     {n for n in "ab" if "{%s}" % n in texts["en"][key]}, key)
                    value.format(a=1, b=2)

    def test_pause_without_a_tap_stays_paused(self):
        self.start(Printer([YELLOW, WHITE, RED, BLACK]), "screen", [[None, None, None, 0], [None] * 4])
        self.change(state="paused")
        self.check(3, "paused")

    def test_runout_uses_the_remembered_description(self):
        self.start(Printer([YELLOW, WHITE, RED, BLACK]), "screen", [[None, None, None, 1]])
        with self.printer.lock:
            self.printer.exist[3], self.printer.vendors[3], self.printer.types[3] = False, "NONE", "NONE"
        self.stop_spool(code=0)
        self.check(1)
        self.assertEqual(self.printer.vendors[3], "NONE")

    def test_other_errors_are_left_alone(self):
        self.start(Printer([YELLOW, BLACK, RED, BLACK]))
        self.change(state="paused", error={"id": 522, "index": 3, "code": 1})
        self.check(3, "paused")


if __name__ == "__main__":
    unittest.main()
