#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Tests for the pool that runs the read commands of firmware-config.py."""

import concurrent.futures
import importlib.util
import json
import os
import tempfile
import threading
import time
import unittest
import urllib.request
from http.server import ThreadingHTTPServer

OVERLAY_DIR = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
FIRMWARE_CONFIG_PY = os.path.join(OVERLAY_DIR, "root/usr/local/bin/firmware-config.py")

spec = importlib.util.spec_from_file_location("firmware_config", FIRMWARE_CONFIG_PY)
fc = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fc)


def setting(get_cmd, **extra):
    return {"label": "S", "get_cmd": get_cmd, "default": "def", "options": {}, **extra}


class ReadPoolTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = tmp.name
        self.timeout = fc.READ_TIMEOUT
        self.addCleanup(setattr, fc, "READ_TIMEOUT", self.timeout)

    def path(self, name):
        return os.path.join(self.tmp, name)

    def serve(self, **functions):
        class Handler(fc.FirmwareConfigHandler):
            html_dir = self.tmp
            read_pool = fc.ReadPool(fc.READ_WORKERS)

        Handler.functions = functions
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        self.url = f"http://127.0.0.1:{server.server_address[1]}"
        return Handler.read_pool

    def get(self, path):
        with urllib.request.urlopen(self.url + path, timeout=30) as r:
            return json.load(r)

    def post(self, path):
        req = urllib.request.Request(self.url + path, method="POST")
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read().decode()

    def wait_for(self, path):
        deadline = time.monotonic() + 5
        while not os.path.exists(path):
            self.assertLess(time.monotonic(), deadline, f"{path} not created")
            time.sleep(0.01)

    def test_overlapping_page_loads_use_at_most_the_pool_size(self):
        lock = threading.Lock()
        active = peak = 0
        real_run = fc.run_read_cmd

        def tracked_run(cmd):
            nonlocal active, peak
            with lock:
                active += 1
                peak = max(peak, active)
            try:
                return real_run(cmd)
            finally:
                with lock:
                    active -= 1

        fc.run_read_cmd = tracked_run
        self.addCleanup(setattr, fc, "run_read_cmd", real_run)
        self.serve(
            status={"s": {"items": [{"label": str(i), "cmd": f"sleep 0.05; echo {i}"} for i in range(8)]}},
            settings={"g": {"items": {str(i): setting(["sh", "-c", f"sleep 0.05; echo s{i}"]) for i in range(8)}}},
        )
        with concurrent.futures.ThreadPoolExecutor(16) as clients:
            results = list(clients.map(self.get, ["/api/status", "/api/settings"] * 8))
        self.assertEqual(peak, fc.READ_WORKERS)
        for status, settings in zip(results[::2], results[1::2]):
            self.assertEqual([i["value"] for i in status["s"]["items"]], [str(i) for i in range(8)])
            self.assertEqual([i["current"] for i in settings["g"]["items"]], [f"s{i}" for i in range(8)])

    def test_identical_running_commands_are_shared_but_not_cached(self):
        runs = self.path("runs")
        pool = self.serve(status={"s": {"items": [{"label": "L", "cmd": f"echo x >> {runs}; sleep 0.5; echo ok"}]}})
        with concurrent.futures.ThreadPoolExecutor(5) as clients:
            list(clients.map(self.get, ["/api/status"] * 5))
        with open(runs) as f:
            self.assertEqual(len(f.readlines()), 1)
        self.get("/api/status")
        with open(runs) as f:
            self.assertEqual(len(f.readlines()), 2)
        self.assertEqual(pool._inflight, {})

    def test_read_after_a_change_does_not_share_an_older_command(self):
        value, started = self.path("value"), self.path("started")
        with open(value, "w") as f:
            f.write("old")
        # Reads the value first, then stays in flight until after the change.
        get_cmd = ["sh", "-c", f"v=$(cat {value}); touch {started}; sleep 1; echo $v"]
        options = {"new": {"label": "New", "cmd": ["sh", "-c", f"printf new > {value}"]}}
        self.serve(settings={"g": {"items": {"k": setting(get_cmd, options=options)}}})
        with concurrent.futures.ThreadPoolExecutor(1) as client:
            before = client.submit(self.get, "/api/settings")
            self.wait_for(started)
            self.assertIn("SUCCESS:", self.post("/api/settings/k/new"))
            self.assertFalse(before.done())
            after = self.get("/api/settings")
            self.assertEqual(before.result()["g"]["items"][0]["current"], "old")
        self.assertEqual(after["g"]["items"][0]["current"], "new")

    def test_if_cmd_gates_the_command(self):
        ran = self.path("ran")
        self.serve(
            status={
                "no": {"if_cmd": "false", "items": [{"label": "L", "cmd": f"touch {ran}; echo x"}]},
                "empty": {"if_cmd": "true", "items": [{"label": "L", "cmd": "true"}]},
                "yes": {"if_cmd": "true", "items": [{"label": "L", "cmd": "echo x"}, {"label": "N"}]},
            },
            settings={"g": {"items": {
                "no": setting(["touch", ran], if_cmd="false"),
                "yes": setting(["echo", "v"], if_cmd="true"),
            }}},
            actions={"g": {"items": {"no": {"if_cmd": "false"}, "yes": {"if_cmd": "true"}, "always": {}}}},
        )
        status = self.get("/api/status")
        self.assertEqual(list(status), ["yes"])
        self.assertEqual([i["value"] for i in status["yes"]["items"]], ["x", None])
        self.assertEqual([(i["id"], i["current"]) for i in self.get("/api/settings")["g"]["items"]], [("yes", "v")])
        self.assertEqual([i["id"] for i in self.get("/api/actions")["g"]["items"]], ["yes", "always"])
        self.assertFalse(os.path.exists(ran))

    def test_failed_command_uses_the_default(self):
        self.serve(
            settings={"g": {"items": {
                "fails": setting(["sh", "-c", "echo x; exit 1"]),
                "missing": setting(["/no/such/command"]),
                "ok": setting(["echo", "on"]),
            }}},
            links={k: {"url": k, "icon": "", "label": k, "condition": {"setting": k, "value": v}}
                   for k, v in (("fails", "def"), ("ok", "on"), ("missing", "other"))},
        )
        self.assertEqual([i["current"] for i in self.get("/api/settings")["g"]["items"]], ["def", "def", "on"])
        self.assertEqual([i["url"] for i in self.get("/api/links")], ["fails", "ok"])

    def test_timeout_frees_the_worker_and_kills_children(self):
        fc.READ_TIMEOUT = 0.3
        alive = self.path("alive")
        start = time.monotonic()
        self.assertIsNone(fc.run_read_cmd(f"(sleep 1; touch {alive}) | cat; true"))
        self.assertLess(time.monotonic() - start, 0.9)
        time.sleep(1.2)
        self.assertFalse(os.path.exists(alive))

    def test_timeout_does_not_include_time_in_the_queue(self):
        fc.READ_TIMEOUT = 1
        pool = fc.ReadPool(1)
        futures = [pool.submit(f"sleep 0.6; echo {i}") for i in range(3)]
        self.assertEqual([f.result() for f in futures], [(0, "0"), (0, "1"), (0, "2")])

    def test_action_runs_while_the_pool_is_full(self):
        pool = self.serve(actions={"g": {"items": {"ping": {"message": "ok", "cmd": ["echo", "pong"]}}}})
        busy = [pool.submit(f"sleep 2; echo {i}") for i in range(fc.READ_WORKERS * 2)]
        self.assertIn("pong", self.post("/api/action/ping"))
        self.assertFalse(any(f.done() for f in busy))


if __name__ == "__main__":
    unittest.main(verbosity=2)
