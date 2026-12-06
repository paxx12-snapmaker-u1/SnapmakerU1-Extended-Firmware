#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
"""Tests for overlay 18-openrfid-socket-exporter (fixes #660).

Run via test/run.sh, which clones the pinned upstream OpenRFID source
(the same SHA the 64-app-openrfid pre-script installs) and applies the
vendored patch exactly as the build does. Env vars:

    OPENRFID_SRC  path to a checkout of upstream OpenRFID (required)
    REPO_ROOT     path to this firmware repo checkout (required)

Hardware modules (spidev, gpiod) are stubbed: only the exporter/config
path is exercised, never the RFID readers.

What is covered:
  - the vendor patch applies cleanly with the repo's exact patch command
    (patch -F 0) and the patched tree compiles/imports;
  - main.py registers the moonraker_socket_exporter entity type;
  - the exporter delivers printer.filament_detect.set over a fake
    Moonraker unix socket (skipping interleaved notifications) and
    reports -- rather than raises -- a Moonraker RPC error;
  - every shipped exporter section uses the socket exporter with the
    right socket path and RPC method, and no webhook_exporter section
    remains in the shipped configs;
  - the rendered socket params are identical to the old webhook bodies
    (same payload, only the transport changed);
  - NEGATIVE CONTROL: the old webhook exporter against an HTTP stub that
    enforces auth logs a 401 failure and sets nothing, exactly as reported
    in #660, and succeeds once the X-Api-Key header is present -- proving
    this harness catches the bug and that auth, not the payload, was the
    failure.
"""

import asyncio
import configparser
import http.server
import json
import logging
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace

# --- hardware stubs: main.py imports bus modules that need spidev/gpiod ---
import types

for _mod in ("spidev", "gpiod"):
    sys.modules.setdefault(_mod, types.ModuleType(_mod))
sys.modules["gpiod"].Chip = object

REPO_ROOT = Path(os.environ["REPO_ROOT"])
OPENRFID_SRC = Path(os.environ["OPENRFID_SRC"])
OVERLAY = REPO_ROOT / "overlays/firmware-extended/18-openrfid-socket-exporter"
OPENRFID_ROOT = REPO_ROOT / "overlays/firmware-extended/64-app-openrfid/root/usr/local/share/openrfid"

SOCKET_PATH = "/oem/printer_data/comms/moonraker.sock"
RPC_METHOD = "printer.filament_detect.set"

SHIPPED_CONFIGS = [
    OPENRFID_ROOT / "extended/openrfid_u1_base.cfg",
    OPENRFID_ROOT / "extended/openrfid_u1_generic.cfg",
    OPENRFID_ROOT / "extended/openrfid_u1_vendor.cfg",
]
# Same files as committed before this fix -- old webhook templates
# (resolved by _git_show in the test file).
CFG_REL = [
    "overlays/firmware-extended/64-app-openrfid/root/usr/local/share/openrfid/extended/openrfid_u1_base.cfg",
    "overlays/firmware-extended/64-app-openrfid/root/usr/local/share/openrfid/extended/openrfid_u1_generic.cfg",
    "overlays/firmware-extended/64-app-openrfid/root/usr/local/share/openrfid/extended/openrfid_u1_vendor.cfg",
]

# Realistic tag-read fixtures: what a Snapmaker PLA tag decodes to.
SCAN = {
    "uid": "04112233445566",
    "tag_type": "MifareUltralight",
}
FILAMENT = {
    "manufacturer": "Snapmaker",
    "type": "PLA",
    "modifiers": ["Silk"],
    "hotend_min_temp_c": 190,
    "hotend_max_temp_c": 220,
    "bed_temp_c": 60,
    "alpha": 255,
    "rgb": 16711680,
    "colors_rgba": [16711680, 65280, 255, 0, 0],
}


def _namespace(d):
    return SimpleNamespace(**d, to_dict=lambda: dict(d))


def _context(slot=2):
    return {
        "scan": _namespace(SCAN),
        "filament": _namespace(FILAMENT),
        "reader": {"name": "r", "slot": slot},
    }


def _parse_cfg(text):
    parser = configparser.ConfigParser(interpolation=None)
    parser.read_string(text)
    return {s: dict(parser.items(s)) for s in parser.sections()}


def _git_show(rel_path):
    """Old (pre-fix) text of a shipped config: the parent of the commit
    that introduced this overlay, or HEAD while the overlay is still
    uncommitted -- either way, the tree before the webhook sections
    were retyped."""
    log = subprocess.run(
        ["git", "-C", str(REPO_ROOT), "log", "--diff-filter=A",
         "--format=%H", "-1", "--",
         "overlays/firmware-extended/18-openrfid-socket-exporter"],
        capture_output=True, text=True,
    )
    ref = f"{log.stdout.strip()}^" if log.stdout.strip() else "HEAD"
    return subprocess.check_output(
        ["git", "-C", str(REPO_ROOT), "show", f"{ref}:{rel_path}"],
        text=True,
    )


class ListHandler(logging.Handler):
    def __init__(self):
        super().__init__()
        self.records = []

    def emit(self, record):
        self.records.append(record.getMessage())


def run_fake_moonraker(path, replies, received):
    """Fake Moonraker unix-socket server. `replies` is a list of messages
    sent back after the request; a notification is always sent first so
    the exporter must skip non-matching ids (as the real Moonraker does)."""
    ready = threading.Event()

    async def handle(reader, writer):
        request = json.loads((await reader.readuntil(b"\x03"))[:-1])
        received.append(request)
        for message in (
            {"jsonrpc": "2.0", "method": "notify_proc_stat_update", "params": []},
            *replies(request),
        ):
            writer.write(json.dumps(message).encode() + b"\x03")
        await writer.drain()
        writer.close()

    async def serve():
        server = await asyncio.start_unix_server(handle, path)
        ready.set()
        async with server:
            await asyncio.sleep(5)

    thread = threading.Thread(target=lambda: asyncio.run(serve()), daemon=True)
    thread.start()
    assert ready.wait(5), "fake moonraker did not start"


class AuthEnforcingHandler(http.server.BaseHTTPRequestHandler):
    """Stands in for Moonraker with force_logins: true: 401 unless the
    request carries the right X-Api-Key header."""
    protocol_version = "HTTP/1.1"

    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        self.server.received.append(
            {"path": self.path, "headers": dict(self.headers), "body": body}
        )
        if self.headers.get("X-Api-Key") == "test-key":
            payload = b'{"result": "ok"}'
            self.send_response(200)
        else:
            payload = b'{"error": "Unauthorized"}'
            self.send_response(401)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_POST = _handle

    def log_message(self, *args):  # keep test output clean
        pass


class SocketExporterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="openrfid-660-")
        cls.work = Path(cls.tmp) / "src"
        shutil.copytree(OPENRFID_SRC / "src", cls.work)
        # Apply the vendor patch exactly as the 64-app-openrfid pre-script does.
        patch = OVERLAY / "vendor/01-register-moonraker-socket-exporter.patch"
        result = subprocess.run(
            ["patch", "-F", "0", "--no-backup-if-mismatch", "-d", str(cls.work),
             "-p1"],
            stdin=patch.open("rb"),
            capture_output=True, text=True,
        )
        assert result.returncode == 0, f"patch failed:\n{result.stdout}\n{result.stderr}"
        shutil.copy(
            OVERLAY / "vendor/moonraker_socket.py",
            cls.work / "exporters/moonraker_socket.py",
        )
        for name in ("main.py", "exporters/moonraker_socket.py"):
            subprocess.run(
                [sys.executable, "-m", "py_compile", str(cls.work / name)],
                check=True,
            )
        sys.path.insert(0, str(cls.work))
        import main  # noqa: E402  (needs the patched tree on sys.path)

        cls.main = main

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)
        sys.path.remove(str(cls.work))

    def test_main_registers_socket_exporter(self):
        entity = self.main.create_configurable_entity(
            "moonraker_socket_exporter test",
            {"__name": "test", "event": "tag_read",
             "moonraker_socket_path": SOCKET_PATH, "rpc_method": RPC_METHOD,
             "params_json_template": '{"channel":{{ reader.slot }}}'},
        )
        from exporters.moonraker_socket import MoonrakerSocketExporter

        self.assertIsInstance(entity, MoonrakerSocketExporter)
        self.assertEqual(entity.rpc_method, RPC_METHOD)

    def test_socket_exporter_delivers_set_over_unix_socket(self):
        with tempfile.TemporaryDirectory() as directory:
            sock = os.path.join(directory, "moonraker.sock")
            received = []
            run_fake_moonraker(
                sock,
                lambda req: [{"jsonrpc": "2.0", "id": req["id"], "result": "ok"}],
                received,
            )
            # Use the real shipped vendor success section, as main.py parses it.
            cfg = _parse_cfg((OPENRFID_ROOT / "extended/openrfid_u1_vendor.cfg").read_text())
            section = cfg["moonraker_socket_exporter success_exporter"]
            section["__name__"] = "success_exporter"
            section["moonraker_socket_path"] = sock  # fake server, not the real path
            exporter = self.main.create_configurable_entity(
                "moonraker_socket_exporter success_exporter", section)
            exporter.export_data(_namespace(SCAN), _namespace(FILAMENT),
                                 SimpleNamespace(name="r", slot=2))
            self.assertEqual(len(received), 1)
            self.assertEqual(received[0]["method"], RPC_METHOD)
            params = received[0]["params"]
            self.assertEqual(params["channel"], 2)
            self.assertEqual(params["info"]["VENDOR"], "Snapmaker")
            self.assertEqual(params["info"]["MAIN_TYPE"], "PLA")
            self.assertEqual(params["info"]["SUB_TYPE"], "Silk")
            self.assertEqual(params["info"]["CARD_UID"], [4, 17, 34, 51, 68, 85, 102])
            self.assertEqual(params["info"]["CARD_TYPE"], "NTAG")

    def test_socket_exporter_reports_rpc_error_without_raising(self):
        handler = ListHandler()
        logging.getLogger().addHandler(handler)
        try:
            with tempfile.TemporaryDirectory() as directory:
                sock = os.path.join(directory, "moonraker.sock")
                run_fake_moonraker(
                    sock,
                    lambda req: [{"jsonrpc": "2.0", "id": req["id"],
                                  "error": {"code": -32601, "message": "Method not found"}}],
                    [],
                )
                exporter = self.main.create_configurable_entity(
                    "moonraker_socket_exporter test",
                    {"__name": "test", "event": "tag_read",
                     "moonraker_socket_path": sock, "rpc_method": RPC_METHOD,
                     "params_json_template": '{"channel":{{ reader.slot }}}'},
                )
                # Must not raise: a failed export is logged, not fatal.
                exporter.export_data(None, None, SimpleNamespace(name="r", slot=0))
        finally:
            logging.getLogger().removeHandler(handler)
        self.assertTrue(any("Method not found" in m for m in handler.records),
                        f"RPC error not logged: {handler.records}")

    def test_shipped_configs_use_socket_exporter_only(self):
        for path in SHIPPED_CONFIGS:
            cfg = _parse_cfg(path.read_text())
            exporters = {s: c for s, c in cfg.items()
                         if s.split(" ", 1)[0].endswith("_exporter")}
            self.assertTrue(exporters, f"no exporter sections in {path.name}")
            for section, values in exporters.items():
                kind = section.split(" ", 1)[0]
                self.assertEqual(kind, "moonraker_socket_exporter",
                                 f"{path.name}: {section} still uses {kind}")
                self.assertEqual(values["moonraker_socket_path"], SOCKET_PATH)
                self.assertEqual(values["rpc_method"].strip(), RPC_METHOD)
                self.assertNotIn("url", values, f"{path.name}: {section} still has a URL")
                self.assertIn("params_json_template", values)

    def test_socket_params_identical_to_old_webhook_bodies(self):
        """Same payload, only the transport changed: render the old webhook
        body_json_template (from HEAD) and the new params_json_template
        with the same context and compare."""
        import jinja2

        for rel, path in zip(CFG_REL, SHIPPED_CONFIGS):
            old = _parse_cfg(_git_show(rel))
            new = _parse_cfg(path.read_text())
            old_exporters = {s: c for s, c in old.items()
                             if s.split(" ", 1)[0] == "webhook_exporter"}
            new_exporters = {s: c for s, c in new.items()
                             if s.split(" ", 1)[0] == "moonraker_socket_exporter"}
            self.assertEqual(
                {s.split(" ", 1)[1] for s in old_exporters},
                {s.split(" ", 1)[1] for s in new_exporters},
                f"{path.name}: exporter sections renamed, not just retyped",
            )
            env = jinja2.Environment()
            for name in {s.split(" ", 1)[1] for s in old_exporters}:
                old_body = json.loads(env.from_string(
                    old_exporters[f"webhook_exporter {name}"]["body_json_template"]
                ).render(_context()))
                new_params = json.loads(env.from_string(
                    new_exporters[f"moonraker_socket_exporter {name}"]["params_json_template"]
                ).render(_context()))
                self.assertEqual(new_params, old_body,
                                 f"{path.name}: {name} payload changed")


class WebhookNegativeControlTests(unittest.TestCase):
    """Negative control: the OLD webhook path against a Moonraker that
    enforces auth. Proves the harness reproduces the #660 failure and
    would catch a regression back to webhooks."""

    def _run_webhook(self, headers):
        """Runs the OLD webhook exporter once against the auth-enforcing
        stub. Returns (requests the stub saw, log lines the exporter
        wrote). The exporter swallows failures and logs them, so the
        log -- not an exception -- is where a 401 shows up."""
        sys.path.insert(0, str(OPENRFID_SRC / "src"))
        try:
            from exporters.webhook import WebhookExporter

            handler = ListHandler()
            logger = logging.getLogger("exporter:success_exporter")
            logger.addHandler(handler)
            logger.setLevel(logging.DEBUG)
            server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), AuthEnforcingHandler)
            server.received = []
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                exporter = WebhookExporter({
                    "__name": "success_exporter", "event": "tag_read",
                    "method": "POST",
                    "url": f"http://127.0.0.1:{server.server_address[1]}/printer/filament_detect/set",
                    "headers": headers,
                    "body_json_template": '{"channel":{{ reader.slot }}}',
                })
                exporter.export_data(None, None, SimpleNamespace(name="r", slot=2))
                return server.received, handler.records
            finally:
                server.shutdown()
                server.server_close()
                logger.removeHandler(handler)
        finally:
            sys.path.remove(str(OPENRFID_SRC / "src"))

    def test_webhook_without_auth_header_fails_401(self):
        received, records = self._run_webhook({})
        # The request reached the auth-enforcing server and was refused...
        self.assertEqual(len(received), 1)
        self.assertNotIn("X-Api-Key", received[0]["headers"])
        # ...and the exporter logged the 401 failure: the filament data
        # was never set. This is the #660 failure, reproduced.
        self.assertTrue(any("Failed to export data via webhook" in m for m in records),
                        f"no export failure logged: {records}")
        self.assertTrue(any("401" in m for m in records),
                        f"no 401 in export log: {records}")

    def test_webhook_with_api_key_header_succeeds(self):
        received, records = self._run_webhook({"X-Api-Key": "test-key"})
        self.assertEqual(len(received), 1)
        self.assertEqual(json.loads(received[0]["body"]), {"channel": 2})
        self.assertFalse(any("Failed to export data via webhook" in m for m in records),
                         f"unexpected export failure: {records}")


if __name__ == "__main__":
    for var in ("REPO_ROOT", "OPENRFID_SRC"):
        if var not in os.environ:
            sys.exit(f"error: {var} is not set; run via test/run.sh")
    unittest.main(verbosity=2)
