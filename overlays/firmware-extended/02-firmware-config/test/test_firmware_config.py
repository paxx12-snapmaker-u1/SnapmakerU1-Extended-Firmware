#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Focused tests for firmware-config.py in-process `extended-config.py get`
parity and bounded read-endpoint subprocess concurrency.
"""

import concurrent.futures
import importlib.util
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

OVERLAY_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
FIRMWARE_CONFIG_PY = os.path.join(OVERLAY_DIR, "root/usr/local/bin/firmware-config.py")
EXTENDED_CONFIG_PY = os.path.join(OVERLAY_DIR, "root/usr/local/bin/extended-config.py")
DEFAULT_EXTENDED_CFG = os.path.join(
    OVERLAY_DIR, "root/usr/local/share/firmware-config/extended/extended2.cfg"
)

spec = importlib.util.spec_from_file_location("firmware_config", FIRMWARE_CONFIG_PY)
fc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fc)


def run_ext_cfg(*args):
    res = subprocess.run(
        [sys.executable, EXTENDED_CONFIG_PY, *args], capture_output=True, text=True
    )
    return res.returncode, res.stdout.strip()


class TestInProcessConfigGet(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfg = os.path.join(self.tmp.name, "extended2.cfg")
        shutil.copyfile(DEFAULT_EXTENDED_CFG, self.cfg)

    def tearDown(self):
        self.tmp.cleanup()

    def test_parity_with_extended_config_cli(self):
        missing = os.path.join(self.tmp.name, "missing.cfg")
        malformed = os.path.join(self.tmp.name, "malformed.cfg")
        with open(malformed, "w") as f:
            f.write("orphan_key: value\n")

        cases = [
            (self.cfg, "web", "frontend", "fluidd"),
            (self.cfg, "components", "rfid", "snapmaker"),
            (self.cfg, "spoolman", "host", ""),
            (self.cfg, "web", "frontend", None),
            (self.cfg, "web", "no_such_key", None),
            (missing, "web", "frontend", "fluidd"),
            (missing, "web", "frontend", None),
            (malformed, "web", "frontend", "fluidd"),
        ]
        for path, section, key, default in cases:
            args = ["get", path, section, key] + ([] if default is None else [default])
            with self.subTest(args=args):
                want = run_ext_cfg(*args)
                got = fc._try_run_extended_config_get([fc.EXTENDED_CONFIG_BIN, *args])
                self.assertEqual(got, want)

    def test_ignores_non_get_and_other_commands(self):
        self.assertIsNone(fc._try_run_extended_config_get([fc.EXTENDED_CONFIG_BIN, "has", self.cfg, "web"]))
        self.assertIsNone(fc._try_run_extended_config_get([fc.EXTENDED_CONFIG_BIN, "add", self.cfg, "web", "k", "v"]))
        self.assertIsNone(fc._try_run_extended_config_get(["bash", "-c", "echo hi"]))


class TestReadConcurrencyLimit(unittest.TestCase):
    def _start_server(self, functions):
        class Handler(fc.FirmwareConfigHandler):
            html_dir = "/tmp"
            _read_cmd_semaphore = threading.Semaphore(fc.MAX_CONCURRENT_READ_CMDS)

        Handler.functions = functions
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        return server, Handler

    def test_caps_concurrent_read_subprocesses(self):
        active = 0
        max_active = 0
        lock = threading.Lock()
        real_run = subprocess.run

        def tracked_run(*args, **kwargs):
            nonlocal active, max_active
            with lock:
                active += 1
                max_active = max(max_active, active)
            try:
                return real_run(*args, **kwargs)
            finally:
                with lock:
                    active -= 1

        functions = {
            "status": {"s": {"title": "S", "items": [{"label": "L", "cmd": "sleep 0.1; echo ok"}]}},
            "settings": {
                "g": {
                    "label": "G",
                    "items": {
                        "k": {
                            "label": "K",
                            "get_cmd": ["bash", "-c", "sleep 0.1; echo v"],
                            "options": {"v": {"label": "V", "cmd": ["true"]}},
                            "default": "v",
                        }
                    },
                }
            },
            "links": {}, "actions": {}, "quick_actions": {}, "upgrade_url": {}, "upgrade_upload": {},
        }
        server, _ = self._start_server(functions)
        port = server.server_address[1]
        orig_run = fc.subprocess.run
        fc.subprocess.run = tracked_run
        try:
            def get(path):
                with urllib.request.urlopen(f"http://127.0.0.1:{port}{path}", timeout=10) as r:
                    self.assertEqual(r.status, 200)

            with concurrent.futures.ThreadPoolExecutor(max_workers=10) as pool:
                futs = [pool.submit(get, "/api/status" if i % 2 == 0 else "/api/settings") for i in range(10)]
                for f in futs:
                    f.result()
            self.assertEqual(max_active, fc.MAX_CONCURRENT_READ_CMDS)
        finally:
            fc.subprocess.run = orig_run
            server.shutdown()
            server.server_close()

    def test_post_action_not_blocked_when_read_permits_exhausted(self):
        functions = {
            "status": {}, "settings": {}, "links": {}, "quick_actions": {},
            "upgrade_url": {}, "upgrade_upload": {},
            "actions": {
                "g": {
                    "label": "Actions",
                    "items": {"ping": {"label": "Ping", "message": "ok", "cmd": ["echo", "pong"]}},
                }
            },
        }
        server, handler_cls = self._start_server(functions)
        port = server.server_address[1]
        # Exhaust every read permit and require the POST action to complete before releasing them.
        for _ in range(fc.MAX_CONCURRENT_READ_CMDS):
            handler_cls._read_cmd_semaphore.acquire()
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/action/ping", method="POST")
            with urllib.request.urlopen(req, timeout=5) as r:
                body = r.read().decode()
                self.assertEqual(r.status, 200)
                self.assertIn("SUCCESS:", body)
        finally:
            for _ in range(fc.MAX_CONCURRENT_READ_CMDS):
                handler_cls._read_cmd_semaphore.release()
            server.shutdown()
            server.server_close()


if __name__ == "__main__":
    unittest.main(verbosity=2)
