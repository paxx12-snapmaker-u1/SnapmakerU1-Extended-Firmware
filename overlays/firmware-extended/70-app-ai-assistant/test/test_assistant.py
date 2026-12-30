#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# This firmware's part of Ask AI: the plugins of the U1 and of each feature
# (plugins.d in each overlay), documents and prompt, the Firmware Config entries, the
# init script and the injector. ai-assistant itself is tested in
# its own repository (deps/ai-assistant). Run: python3 test/test_assistant.py

import importlib.util
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
OVERLAY = HERE.parent
OVERLAYS = OVERLAY.parent  # overlays/firmware-extended
SHARE = OVERLAY / "root/usr/local/share/printer-ai-assistant"
APP = OVERLAYS.parent.parent / "deps/ai-assistant"
sys.path[:0] = [str(APP), str(APP / "dev")]

# the app's tests, for their fake Moonraker and base class (both files are test_assistant.py)
_spec = importlib.util.spec_from_file_location("app_tests", APP / "tests/test_assistant.py")
app_tests = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(app_tests)

from ai_assistant import knowledge, plugins, prompt  # noqa: E402
from ai_assistant.tools import Toolbox  # noqa: E402

# every overlay's plugin, as the image has them in one plugins.d
PLUGINS = {p.stem: p for p in sorted(OVERLAYS.glob("*/root/usr/local/share/printer-ai-assistant/plugins.d/*.py"))}


def plugin(name):
    spec = importlib.util.spec_from_file_location("fw_plugin_" + name, PLUGINS[name])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


u1, firmware_config, camera, touchscreen, pushraker = (
    plugin(n) for n in ("u1", "firmware_config", "camera", "touchscreen", "pushraker"))


class U1Base(app_tests.Base):
    """A toolbox with this firmware's documents and plugins, and its own extended2.cfg."""

    def setUp(self):
        super().setUp()
        self.cfg.llms_dir = str(SHARE / "llms")
        self.cfg.prompt_file = str(SHARE / "llms/prompt.md")
        self.cfg.cameras["usb"] = self.cfg.cameras["internal"].replace("/webcam/", "/webcam2/")
        self.extended = Path(self.tmp.name, "extended2.cfg")
        self.extended.write_text("[camera]\ninternal: paxx12\nusb: none\n[spoolman]\nhost: http://x:7912\n")
        self.tb = self.toolbox()

    def toolbox(self, screen_url="http://127.0.0.1:9"):
        """Every shipped plugin, with this test's extended2.cfg and Remote Screen."""
        tb = Toolbox(self.cfg, self.tb.mr, self.journal, self.tb.confirmer)
        options = {"u1": {"extended_cfg": str(self.extended)}, "camera": {"extended_cfg": str(self.extended)},
                   "firmware_config": {"extended_cfg": str(self.extended), "tool": "/bin/false"},
                   "touchscreen": {"screen_url": screen_url}}
        for name in PLUGINS:
            plugin(name).register(plugins.Context(tb, str(PLUGINS[name])), **options.get(name, {}))
        return tb

    def dropin(self, name, text):
        d = Path(self.cfg.llms_d_dir)
        d.mkdir(exist_ok=True)
        (d / name).write_text(text)


class PluginTests(U1Base):
    def test_every_feature_plugin_loads_from_one_folder(self):
        """The image puts every overlay's plugin into one plugins.d: they load side by
        side, as the daemon loads them (one that fails would be left out)."""
        self.assertTrue({"u1", "firmware_config", "rfid", "camera", "touchscreen", "afc_lite", "pushraker"} <= set(PLUGINS))
        self.cfg.plugins, self.cfg.plugins_d_dir = [], ""
        tb = Toolbox(self.cfg, self.tb.mr, self.journal, self.tb.confirmer)
        self.assertEqual(plugins.load(tb, [str(p) for p in PLUGINS.values()]), list(PLUGINS))
        for name in ("load_filament", "set_filament_info", "set_extended_config", "tap_touchscreen",
                     "get_notifications", "set_notifications", "test_notification"):
            self.assertIn(name, tb.tools)
        self.assertTrue({"LANE_UNLOAD", "AUTO_FEEDING"} <= tb.motion)

    def test_filament_tools(self):
        self.printer.state = "standby"
        self.answers = [True]
        r = self.call("unload_filament", tool=0)
        self.assertFalse(r[0], r)
        self.assertEqual(self.printer.gcode[-1], "AUTO_FEEDING EXTRUDER=0 UNLOAD=1")
        self.assertIn("Unload filament from T0", self.asked[-1])
        self.answers = [False]
        self.assertTrue(self.call("load_filament", tool=2)[0])  # declined: not sent
        self.assertNotIn("AUTO_FEEDING EXTRUDER=2 LOAD=1", self.printer.gcode)
        self.answers = [True]
        self.assertFalse(self.call("load_filament", tool=2)[0])
        self.assertEqual(self.printer.gcode[-1], "AUTO_FEEDING EXTRUDER=2 LOAD=1")
        self.assertTrue(self.call("unload_filament", tool=7)[0])
        # not while printing, and no card is shown for it
        self.printer.state = "printing"
        asked = len(self.asked)
        err, text = self.call("unload_filament", tool=0)
        self.assertTrue(err)
        self.assertIn("printing", text)
        self.assertEqual(len(self.asked), asked)
        # a tool change or a feeding sequence during a print warns like any motion
        self.assertIn("AUTO_FEEDING", self.tb.motion)

    def test_filament_is_what_the_printer_uses_and_what_the_tag_says(self):
        """print_task_config is how the printer is set up (a Spoolman spool decides);
        filament_detect is only the tag. Seen on a U1: T0 set from spool 20 as Generic
        PLA while its tag reads Bambu Lab ASA Wood."""
        st = {"print_task_config": {"filament_vendor": ["Generic", "Devil Design"], "filament_type": ["PLA", "PLA"],
                                    "filament_sub_type": ["", ""], "filament_color_rgba": ["505050FF", "F72323FF"],
                                    "filament_spool_id": [20, 0]},
              "filament_detect": {"info": [
                  {"VENDOR": "Bambu Lab", "MAIN_TYPE": "ASA", "SUB_TYPE": "Wood",
                   "HOTEND_MIN_TEMP": 240, "HOTEND_MAX_TEMP": 270},
                  {"VENDOR": "Devil Design", "MAIN_TYPE": "PLA", "HOTEND_MIN_TEMP": 190, "HOTEND_MAX_TEMP": 230}]}}
        t0, t1 = u1.tool_filament(st, 0), u1.tool_filament(st, 1)
        self.assertEqual((t0["configured"]["type"], t0["configured"]["spoolman_spool"]), ("PLA", 20))
        self.assertEqual(t0["tag"]["MAIN_TYPE"], "ASA")
        self.assertEqual(t0["summary"], "Generic PLA (Spoolman spool 20); tag: Bambu Lab ASA Wood")
        self.assertNotIn("hotend_range", t0)  # the tag is not this filament: its range does not apply
        self.assertEqual((t1["summary"], t1["hotend_range"]), ("Devil Design PLA", [190, 230]))
        self.assertIn("print_task_config", self.tb.status_objects)
        self.assertEqual(self.tb.filament_info.__qualname__, "tool_filament")

    def test_touchscreen_is_seen_and_tapped_through_remote_screen(self):
        import struct
        import zlib
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        import threading
        raw = b"".join(b"\x00" + b"\x00\x00\x00" * 4 for _ in range(2))
        chunk = lambda t, d: struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d))
        png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", 480, 320, 8, 2, 0, 0, 0))
               + chunk(b"IDAT", zlib.compress(raw)) + chunk(b"IEND", b""))
        taps = []

        class Screen(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "image/png")
                self.end_headers()
                self.wfile.write(png)

            def do_POST(self):
                taps.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b'{"status":"ok"}')
        srv = ThreadingHTTPServer(("127.0.0.1", 0), Screen)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(srv.shutdown)
        tb = self.toolbox(screen_url=f"http://127.0.0.1:{srv.server_port}")
        r = tb.call("get_touchscreen", {})
        self.assertEqual(r["content"][0]["mimeType"], "image/png")
        self.assertIn("480x320 pixels", r["content"][1]["text"])
        self.assertIn("hexagon button opens the printer's settings", r["content"][1]["text"])
        # outside the screen (480x320): refused before a card, nothing tapped
        asked = len(self.asked)
        for x, y in ((480, 100), (100, 320), (-1, 5), (2000, 1000)):
            r = tb.call("tap_touchscreen", {"x": x, "y": y, "label": "x", "reason": "test"})
            self.assertTrue(r["isError"], (x, y))
            self.assertIn("480x320 pixels", r["content"][0]["text"])
        self.assertEqual((len(self.asked), taps), (asked, []))
        self.answers = [False]
        r = tb.call("tap_touchscreen", {"x": 400, "y": 290, "label": "Start", "reason": "test"})
        self.assertTrue(r["isError"])
        self.assertEqual(taps, [])  # declined: not tapped
        self.assertIn("Tap \u201cStart\u201d on the touchscreen?", self.asked[-1])
        self.answers = [True]
        r = tb.call("tap_touchscreen", {"x": 400, "y": 290, "label": "Start", "reason": "test"})
        self.assertFalse(r["isError"], r)
        self.assertEqual(taps, ["/touch?x=400&y=290"])
        self.assertIn("Tapped \u201cStart\u201d at (400, 290)", r["content"][1]["text"])
        # Remote Screen off: said so, with the setting
        srv.shutdown()
        srv.server_close()
        r = tb.call("get_touchscreen", {})
        self.assertTrue(r["isError"])
        self.assertIn("/firmware-config/#setting-remote-screen", r["content"][0]["text"])

    def test_firmware_settings_and_cameras(self):
        err, text = self.call("api_request", method="POST", path="/firmware-config/api/settings/ssh/true", reason="x")
        self.assertTrue(err)
        self.assertIn("cannot be changed", text)
        self.assertTrue(self.call("api_request", method="POST", path="/firmware-config/api/action/wipe", reason="x")[0])
        self.assertTrue(self.call("set_extended_config", section="remote_access", option="ssh", value="true")[0])
        self.assertIn("[camera]", self.call("get_extended_config")[1])
        err, text = self.call("get_camera_snapshot", camera="usb")  # [camera] usb: none
        self.assertTrue(err)
        self.assertIn("/firmware-config/#setting-camera-usb", text)

    def test_dropins_follow_extended2_cfg(self):
        self.dropin("spoolman.md", "---\ntitle: Spoolman\nsummary: spools\nrequires: spoolman.host\n---\nx\n")
        self.dropin("usb.md", "---\ntitle: USB\nsummary: usb cam\nrequires: camera.usb != none\n---\nx\n")
        self.dropin("vpn.md", "---\ntitle: VPN\nsummary: v\nrequires: remote_access.vpn\n---\nx\n")
        text = self.call("list_docs")[1]
        self.assertIn("- [Spoolman](llms.d/spoolman.md): spools\n", text)
        self.assertIn("- [USB](llms.d/usb.md): usb cam (not configured)", text)
        self.assertIn("- [VPN](llms.d/vpn.md): v (not configured)", text)
        self.assertTrue(u1.requirement_met("???"))  # malformed counts as met

    def test_notifications_through_pushraker_api(self):
        """pushraker's settings through its API: tokens never read back or shown on the
        card, only the fields given are sent, and api_request cannot reach it."""
        posts = []

        class Pushraker:
            conf = {"enabled": True, "push_enabled": True, "provider": "ntfy", "server": "https://ntfy.sh",
                    "topic": "old", "secret": "", "has_secret": True, "webhook_url": "", "has_webhook_url": False,
                    "email_password": "", "has_email_password": False, "format": 1, "browser_timezone": "UTC",
                    "rows": {"complete": {"enabled": True, "priority": "default", "email": False},
                             "chamber_fault": {"enabled": True, "priority": "high", "email": False}},
                    "templates": {"complete": {"title": "x"}}, "custom": [],
                    "meta": {"providers": ["ntfy", "pushover"], "priorities": ["low", "default", "max"],
                             "help": "x" * 30000,
                             "rows": [{"id": "complete", "label": "Print complete", "available": True},
                                      {"id": "chamber_fault", "label": "Chamber fault", "available": False}]}}

            def get(self, path, **params):
                return {"/server/pushraker/config": self.conf,
                        "/server/pushraker/status": {"summary": "ntfy: old", "version": "0.4.8"}}[path]

            def post(self, path, body=None, timeout=None):
                posts.append((path, body))
                return {"lines": ["Sent to https://ntfy.sh/new"]} if path.endswith("/test") else {"notes": []}

        tb = Toolbox(self.cfg, self.tb.mr, self.journal, self.tb.confirmer)
        ctx = plugins.Context(tb, "pushraker.py")
        ctx.mr = Pushraker()
        pushraker.register(ctx)
        import json
        view = json.loads(tb.call("get_notifications", {})["content"][0]["text"])
        self.assertEqual((view["page"], view["stored"]["secret"], view["templates_changed"]),
                         ("/notifications/", True, ["complete"]))
        self.assertNotIn("secret", view["settings"])
        self.assertEqual(list(view["rows"]), ["complete"])  # not on this printer: left out
        self.assertNotIn("help", json.dumps(view))
        self.assertEqual(view["ntfy_view"]["url"], "https://ntfy.sh/old")  # where to read them
        self.assertTrue(tb.call("set_notifications", {"settings": {"topik": "x"}})["isError"])
        self.answers = [False]
        change = {"settings": {"topic": "new", "secret": "tk_private", "rows": {"complete": {"priority": "max"}}}}
        self.assertTrue(tb.call("set_notifications", change)["isError"])  # declined: nothing sent
        self.assertEqual(posts, [])
        self.assertIn("topic: 'old' -> 'new'", self.asked[-1])
        self.assertNotIn("tk_private", self.asked[-1])
        self.answers = [True]
        self.assertFalse(tb.call("set_notifications", change)["isError"])
        self.assertEqual(posts[-1], ("/server/pushraker/config", change["settings"]))
        self.answers = [True]
        r = tb.call("test_notification", {})
        self.assertFalse(r["isError"], r)
        self.assertEqual(posts[-1][0], "/server/pushraker/test")
        self.assertIn("Sent to", r["content"][0]["text"])
        err, text = self.call("api_request", method="GET", path="/server/pushraker/config")
        self.assertTrue(err)


class DocumentTests(U1Base):
    def test_shipped_dropins(self):
        files = sorted(OVERLAYS.glob("*/root/usr/local/share/printer-ai-assistant/llms.d/*.md"))
        names = {f.name for f in files}
        self.assertTrue({"spoolman.md", "rfid.md", "notifications.md", "camera.md"} <= names, names)
        for f in files:
            meta = knowledge.parse_dropin(f.read_text(), f.stem)
            self.assertTrue(meta["title"] and meta["summary"], f)
            self.assertLessEqual(len(f.read_text().splitlines()), 62, f)
        self.assertEqual(knowledge.parse_dropin((OVERLAYS / "38-feature-spoollink/root/usr/local/share/"
                                                 "printer-ai-assistant/llms.d/spoolman.md").read_text())["requires"],
                         "spoolman.host")

    def test_search_unload_t0_finds_the_afc_command(self):
        afc = OVERLAYS / "31-feature-afc-lite/root/usr/local/share/printer-ai-assistant/llms.d/afc.md"
        self.dropin("afc.md", afc.read_text())
        for q in ("unload T0", "how do I unload tool 0", "unload filament"):
            text = self.call("search_docs", query=q)[1]
            self.assertIn("AUTO_FEEDING EXTRUDER=n UNLOAD=1", text.split("\n\n")[0], q)
            self.assertLess(len(text), 3500, q)
        (Path(self.cfg.llms_d_dir) / "afc.md").unlink()  # the how-to still answers
        self.assertIn("AUTO_FEEDING EXTRUDER=n UNLOAD=1", self.call("search_docs", query="unload T0")[1].split("\n\n")[0])

    def test_u1_prompt_has_the_quick_reference(self):
        text = prompt.rules(self.cfg)
        for needle in ("load_filament(tool)", "unload_filament(tool)", "AUTO_FEEDING", "set_speed_factor",
                       "get_camera_snapshot", "set_filament_info", "extended2.cfg", "set_extended_config",
                       "T0..T3", "search_docs", "Do not announce", "/firmware-config/#setting-"):
            self.assertIn(needle, text)
        self.assertLess(len(text), 6000)  # it is sent with every message
        for name in re.findall(r"\b((?:set|get|load|unload|adjust|pause|resume|cancel|exclude|run)_[a-z_]+)\b", text):
            self.assertIn(name, self.tb.tools, name)  # every tool it names exists


class FirmwareTests(unittest.TestCase):
    def test_firmware_config_setting(self):
        import tempfile
        import yaml
        base = OVERLAY / "root/usr/local/share/firmware-config/functions"
        item = yaml.safe_load((base / "28_settings_integrations_ai_assistant.yaml").read_text())[
            "settings"]["integrations"]["items"]["ai_assistant"]
        self.assertEqual({k: v["label"] for k, v in item["options"].items()},
                         {"none": "Disabled", "enabled": "Enabled", "api": "Enabled, with this API"})
        self.assertEqual([i["name"] for i in item["options"]["api"]["inputs"]], ["LLM_URL", "LLM_KEY", "LLM_MODEL"])
        with tempfile.TemporaryDirectory() as tmp:
            for stored, shown in (("none", "none"), ("", "none"), ("enabled", "enabled"), ("api", "api"),
                                  ("bogus", "none")):
                cfg = Path(tmp, "extended2.cfg")
                cfg.write_text(f"[ai_assistant]\nmode: {stored}\n")
                fake = Path(tmp, "extended-config.py")
                fake.write_text('#!/bin/sh\nsed -n "s/^mode: *//p" "$2"\n')
                fake.chmod(0o755)
                code = item["get_cmd"][-1].replace("/usr/local/bin/extended-config.py", str(fake)).replace(
                    "/home/lava/printer_data/config/extended/extended2.cfg", str(cfg))
                self.assertEqual(subprocess.run(["bash", "-c", code], capture_output=True, text=True).stdout.strip(),
                                 shown, stored)
        actions = yaml.safe_load((base / "29_actions_ai_assistant.yaml").read_text())["actions"]["services"]["items"]
        self.assertEqual({"restart-ai-assistant", "ai-assistant-wipe"}, set(actions))

    def test_init_script_passes_the_api_from_extended2_cfg(self):
        """mode: api puts llm_url, llm_key and llm_model on the daemon's command line,
        each as one argument whatever it contains; the daemon accepts what it gets."""
        import tempfile
        text = (OVERLAY / "root/etc/init.d/S99ai-assistant").read_text()
        self.assertIn('memory_limit "300M"', text)
        func = text[text.index("start_daemon() {"):text.index("\n}\n", text.index("start_daemon() {")) + 3]
        with tempfile.TemporaryDirectory() as tmp:
            values = {"mode": "api", "llm_url": "https://api.example/v1", "llm_key": "sk-a b'\"$x",
                      "llm_model": "openrouter/free"}
            out = Path(tmp, "args")
            stub = Path(tmp, "start-stop-daemon")  # prints the daemon's arguments, one per line
            stub.write_text(f"#!/bin/sh\nwhile [ \"$1\" != -- ]; do shift; done; shift 4\n"
                            f"printf '%s\\n' \"$@\" > {out}\n")
            stub.chmod(0o755)
            script = (f"get() {{ case $1 in {' '.join(f'{k}) printf %s {sh(v)} ;;' for k, v in values.items())} "
                      "*) printf %s \"$2\" ;; esac; }\n"
                      f"MODE=api STATE_DIR=/s USER_DIR=/u SHAREDIR=/share LOGFILE=/l PIDFILE=/p\n{func}\nstart_daemon\n")
            subprocess.run(["sh", "-c", script], check=True, env=dict(os.environ, PATH=f"{tmp}:{os.environ['PATH']}"))
            args = out.read_text().splitlines()
        self.assertEqual(args[args.index("--llm-key") + 1], "sk-a b'\"$x")
        self.assertEqual(args[args.index("--llm-url") + 1], "https://api.example/v1")
        cfg = app_tests.config.from_args(args)  # the daemon parses it
        self.assertEqual((cfg.llm_key, cfg.plugins_d_dir, list(cfg.cameras)), ("sk-a b'\"$x", "/share/plugins.d", ["internal", "usb"]))

    def test_injector_gives_what_the_panel_calls(self):
        inject = (SHARE / "inject.js").read_text()
        chat = (APP / "ai_assistant/web/chat.js").read_text()
        for name in set(re.findall(r"__askAI\.([a-z]+)", chat)) | {"context", "close", "state", "pin", "busy"}:
            self.assertRegex(inject, rf"\b{name}: ", name)


def sh(value):
    return "'" + value.replace("'", "'\\''") + "'"


if __name__ == "__main__":
    unittest.main(verbosity=2)
