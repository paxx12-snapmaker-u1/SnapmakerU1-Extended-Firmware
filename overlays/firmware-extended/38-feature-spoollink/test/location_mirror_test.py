#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Test SpoolLink's Spoolman location mirroring against a fake Spoolman.

Loads the real Moonraker `spoollink` component with stubbed Moonraker parts
and a fake Spoolman HTTP server (in-memory spools, recorded calls). Stdlib
only.

    python3 test/location_mirror_test.py
"""

import asyncio
import importlib.util
import json
import os
import sys

FEATURE_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..")
COMPONENT = os.path.join(FEATURE_DIR, "root/home/lava/moonraker/moonraker/components/spoollink.py")

URL = "http://spoolman.local:7912"
_passes = 0
_failures = 0


def check(label, got, want):
    global _passes, _failures
    if got == want:
        _passes += 1
        print(f"PASS {label}: {got!r}")
    else:
        _failures += 1
        print(f"FAIL {label}: {got!r} (want {want!r})")


def patch_calls(sm):
    return [c for c in sm.calls if c[0] == "PATCH"]


class FakeResponse:
    def __init__(self, status_code, data=None, text=""):
        self.status_code = status_code
        self._data = data
        self._text = text

    def json(self):
        if self._data is None:
            return None
        if isinstance(self._data, (str, bytes, bytearray)):
            return json.loads(self._data)
        return self._data

    def text(self):
        if self._text:
            return self._text
        return json.dumps(self._data) if self._data is not None else ""


class FakeSpoolman:
    """In-memory Spoolman v1 API: GET/PATCH /api/v1/spool/{id}, records calls."""

    def __init__(self, spools):
        self.spools = {sid: dict(s) for sid, s in spools.items()}
        self.calls = []
        self.fail_patch = False

    async def get(self, url, enable_cache=True):
        self.calls.append(("GET", url, None))
        if url == f"{URL}/api/v1/info":
            return FakeResponse(200, {"version": "v0.30.0"})
        if url in (f"{URL}/api/v1/field/spool", f"{URL}/api/v1/field/filament"):
            return FakeResponse(200, [])
        tail = url.rsplit("/", 1)[-1]
        if tail.isdigit():
            spool = self.spools.get(int(tail))
            if spool is None:
                return FakeResponse(404, {"detail": "not found"})
            return FakeResponse(200, spool)
        return FakeResponse(404, {"detail": "unknown"})

    async def request(self, method, url, body=None, **kwargs):
        self.calls.append((method, url, body))
        if self.fail_patch and method == "PATCH":
            raise RuntimeError("PATCH boom")
        tail = url.rsplit("/", 1)[-1]
        if tail.isdigit() and method == "PATCH":
            spool = self.spools.get(int(tail))
            if spool is None:
                return FakeResponse(404, {"detail": "not found"})
            if body and "location" in body:
                spool["location"] = body["location"]
            return FakeResponse(200, spool)
        return FakeResponse(404, {"detail": "unknown"})


class KlippyAPI:
    def __init__(self):
        self.sets = []

    async def _send_klippy_request(self, endpoint, params):
        self.sets.append(params)
        return {}

    async def run_gcode(self, *args):
        pass


class Server:
    error = Exception

    def __init__(self, http_client):
        self.components = {"http_client": http_client, "klippy_apis": KlippyAPI()}

    def lookup_component(self, name):
        return self.components[name]

    def register_remote_method(self, *args):
        pass

    def register_event_handler(self, *args):
        pass


class ConfigHelper:
    error = ValueError

    def __init__(self, values, http_client):
        self.values = values
        self.server = Server(http_client)

    def get_server(self):
        return self.server

    def get(self, key, default=None):
        return self.values.get(key, default)

    def getboolean(self, key, default=False):
        value = self.values.get(key, default)
        if isinstance(value, str):
            return value.strip().lower() in ("1", "true", "yes", "on")
        return bool(value)

    def getchoice(self, key, choices, default_key, force_lowercase=False):
        value = self.values.get(key, default_key)
        value = value.lower() if force_lowercase else value
        if value not in choices:
            raise self.error(f"invalid {key}: {value}")
        return choices[value]


def load(mirror_location="false", printer_name="U1", spools=None):
    if spools is None:
        spools = {}
    sm = FakeSpoolman(spools)
    spec = importlib.util.spec_from_file_location("spoollink", COMPONENT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    values = {"server": URL, "mirror_location": mirror_location,
              "printer_name": printer_name}
    link = module.SpoolLink(ConfigHelper(values, sm))
    return link, sm


async def tests():
    # -- default off: nothing is written -----------------------------------
    link, sm = load(mirror_location="false")
    await link.component_init()
    sm.calls.clear()
    await link._mirror_locations([0, 0, 0, 0], [0, 38, 0, 0])
    check("default off: no Spoolman writes", sm.calls, [])

    # -- bind: mirror new spool to its head --------------------------------
    link, sm = load(mirror_location="true", printer_name="U1",
                    spools={38: {"id": 38, "location": ""}})
    await link.component_init()
    sm.calls.clear()
    await link._mirror_locations([0, 0, 0, 0], [38, 0, 0, 0])
    check("bind T1: set location", patch_calls(sm),
          [("PATCH", f"{URL}/api/v1/spool/38", {"location": "U1 T1"})])
    check("bind T1: spool location stored", sm.spools[38]["location"], "U1 T1")

    # -- rebinding to the same head with the same location: no write -------
    sm.calls.clear()
    await link._mirror_locations([0, 0, 0, 0], [38, 0, 0, 0])
    check("same head same location: idempotent, no write", patch_calls(sm), [])

    # -- replace: clear the old head's spool only when it matches -----------
    link, sm = load(mirror_location="true", printer_name="U1",
                    spools={38: {"id": 38, "location": "U1 T1"}})
    await link.component_init()
    sm.calls.clear()
    await link._mirror_locations([38, 0, 0, 0], [0, 38, 0, 0])
    pc = patch_calls(sm)
    check("replace: clear old head (matched)", pc[0],
          ("PATCH", f"{URL}/api/v1/spool/38", {"location": ""}))
    check("replace: set new head", pc[1],
          ("PATCH", f"{URL}/api/v1/spool/38", {"location": "U1 T2"}))
    check("replace: final location", sm.spools[38]["location"], "U1 T2")

    # -- replace: old head's location does not match: left alone ------------
    link, sm = load(mirror_location="true", printer_name="U1",
                    spools={38: {"id": 38, "location": "Drawer"}})
    await link.component_init()
    sm.calls.clear()
    await link._mirror_locations([38, 0, 0, 0], [0, 38, 0, 0])
    check("replace: old head manual location untouched", patch_calls(sm),
          [("PATCH", f"{URL}/api/v1/spool/38", {"location": "U1 T2"})])

    # -- unbind: manual location ("Drawer") is preserved --------------------
    link, sm = load(mirror_location="true", printer_name="U1",
                    spools={38: {"id": 38, "location": "Drawer"}})
    await link.component_init()
    sm.calls.clear()
    await link._mirror_locations([38, 0, 0, 0], [0, 0, 0, 0])
    check("unbind manual location: left alone", patch_calls(sm), [])
    check("unbind manual location: unchanged", sm.spools[38]["location"], "Drawer")

    # -- unbind: matching location is cleared -------------------------------
    link, sm = load(mirror_location="true", printer_name="U1",
                    spools={38: {"id": 38, "location": "U1 T1"}})
    await link.component_init()
    sm.calls.clear()
    await link._mirror_locations([38, 0, 0, 0], [0, 0, 0, 0])
    check("unbind match: cleared", patch_calls(sm),
          [("PATCH", f"{URL}/api/v1/spool/38", {"location": ""})])
    check("unbind match: spool location cleared", sm.spools[38]["location"], "")

    # -- multi-head swap: T1 <- T2 exchange ---------------------------------
    link, sm = load(mirror_location="true", printer_name="U1",
                    spools={7: {"id": 7, "location": "U1 T1"},
                            38: {"id": 38, "location": "U1 T2"}})
    await link.component_init()
    sm.calls.clear()
    await link._mirror_locations([7, 38, 0, 0], [38, 7, 0, 0])
    check("swap: four writes in head order", patch_calls(sm),
          [("PATCH", f"{URL}/api/v1/spool/7", {"location": ""}),
           ("PATCH", f"{URL}/api/v1/spool/38", {"location": "U1 T1"}),
           ("PATCH", f"{URL}/api/v1/spool/7", {"location": "U1 T2"})])
    check("swap: final locations",
          (sm.spools[7]["location"], sm.spools[38]["location"]),
          ("U1 T2", "U1 T1"))

    # -- best-effort: failing Spoolman never raises --------------------------
    link, sm = load(mirror_location="true", printer_name="U1",
                    spools={7: {"id": 7, "location": ""}})
    await link.component_init()
    sm.fail_patch = True
    sm.calls.clear()
    try:
        await link._mirror_locations([0, 0, 0, 0], [7, 0, 0, 0])
        check("failing Spoolman: no exception raised", True, True)
    except Exception as e:  # pragma: no cover - failure path
        check(f"failing Spoolman: no exception raised ({e!r})", False, True)

    print(f"\n{_passes} passed, {_failures} failed")
    return 1 if _failures else 0


def main():
    try:
        asyncio.run(tests())
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main() or 0)
