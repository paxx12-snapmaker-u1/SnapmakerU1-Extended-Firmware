#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Unit tests for the SpoolLink per-channel CARD_UID guard.

Loads the real Moonraker `spoollink` component with stubbed Moonraker parts
and a canned Spoolman HTTP client — no Docker, no live Spoolman, stdlib only.
Run: python3 spoollink_guard_test.py

Covers the #694 ordering race: a cross-read that wins the first report must
never be applied once the genuine read has landed on another channel, because
`spoollink/set` bypasses `filament_detect/set` and writes straight into
`print_task_config` (which is how the reported duplicate spool IDs
`[1, 3, 21, 21]` land).
"""
import asyncio
import importlib.util
import json
import os
import sys

COMPONENT = os.path.join(os.path.dirname(os.path.realpath(__file__)),
                         "..", "root/home/lava/moonraker/moonraker/components/spoollink.py")

# The UID from the #694 report: channel 2 and channel 3 both reported it.
UID = [0x53, 0x5B, 0x38, 0x84, 0xA3, 0x00, 0x01]
UID_HEX = "".join(f"{b:02X}" for b in UID)
OTHER_UID_HEX = "AABBCCDDEEFF00"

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


# -- Stubs (same shape as spoolman_test.py) ---------------------------------

class Response:
    def __init__(self, status_code, data):
        self.status_code, self._data = status_code, data

    def json(self):
        return json.loads(self._data) if self._data else None

    def text(self):
        return self._data.decode() if self._data else ""


def spool_dict(spool_id, uid_hex):
    return {"id": spool_id,
            "filament": {"material": "PLA",
                         "vendor": {"name": "Snapmaker"},
                         "color_hex": "FFFFFF",
                         "extra": {"variant": "Basic"}},
            "extra": {"card_uids": json.dumps(uid_hex)}}


class FakeHttpClient:
    """Canned Spoolman. `on_first_list` runs once, inside the first
    spool-list GET — the hook the ordering-race test uses to land the
    genuine read while a cross-read resolve is in flight."""
    def __init__(self, spools):
        self.spools = spools
        self.on_first_list = None
        self._listed = False

    async def get(self, url, enable_cache=True):
        if "spool?limit=1000" in url:
            if not self._listed:
                self._listed = True
                if self.on_first_list is not None:
                    self.on_first_list()
            return Response(200, json.dumps(self.spools))
        if "/api/v1/spool/" in url:
            spool_id = int(url.rsplit("/", 1)[-1])
            for spool in self.spools:
                if spool["id"] == spool_id:
                    return Response(200, json.dumps(spool))
            return Response(404, "")
        if url.endswith("/api/v1/info"):
            return Response(200, json.dumps({"version": "0.27.0"}))
        return Response(404, "")

    async def post(self, url, body=None):
        return Response(200, "{}")

    async def delete(self, url):
        return Response(204, "")

    async def request(self, method, url, body=None, **kwargs):
        if method == "GET":
            return await self.get(url)
        if method == "POST":
            return await self.post(url, body)
        return await self.delete(url)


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

    def __init__(self, http_client, klippy_apis):
        self.components = {"http_client": http_client,
                           "klippy_apis": klippy_apis}

    def lookup_component(self, name, default=None):
        return self.components.get(name, default)

    def register_remote_method(self, *args):
        pass

    def register_event_handler(self, *args):
        pass


class ConfigHelper:
    error = ValueError

    def __init__(self, values, server):
        self.values = values
        self.server = server

    def get_server(self):
        return self.server

    def get(self, key, default=None):
        return self.values.get(key, default)

    def getboolean(self, key, default=False):
        return self.values.get(key, default)

    def getchoice(self, key, choices, default_key, force_lowercase=False):
        value = self.values.get(key, default_key)
        value = value.lower() if force_lowercase else value
        if value not in choices:
            raise self.error(f"invalid {key}: {value}")
        return choices[value]


def load_spoollink(spools):
    http_client = FakeHttpClient(spools)
    klippy_apis = KlippyAPI()
    server = Server(http_client, klippy_apis)
    spec = importlib.util.spec_from_file_location("spoollink", COMPONENT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    link = module.SpoolLink(ConfigHelper({"server": "http://127.0.0.1:9"}, server))
    return link, klippy_apis, http_client


# -- Helpers ------------------------------------------------------------------

def fd_status(uids, times):
    """A filament_detect subscription update. `uids` maps channel -> UID
    byte list (or None for no tag); `times` maps channel -> event time."""
    info = []
    for ch in range(4):
        uid = uids.get(ch)
        info.append({"CARD_UID": list(uid) if uid else [0] * 7,
                     "CARD_EVENT_TIME": times.get(ch, 0)})
    return {"filament_detect": {"info": info}}


async def wait_for_sets(klippy_apis, count, tries=200):
    for _ in range(tries):
        if len(klippy_apis.sets) >= count:
            return True
        await asyncio.sleep(0)
    return False


def ok_applies(klippy_apis, channel):
    return [s for s in klippy_apis.sets
            if s.get("channel") == channel and s.get("status", "ok") == "ok"]


def error_sets(klippy_apis, channel):
    return [s for s in klippy_apis.sets
            if s.get("channel") == channel and s.get("status") == "error"]


# -- Tests --------------------------------------------------------------------

async def test_map_records_uids():
    print("A. subscription records the latest CARD_UID per channel")
    link, _, _ = load_spoollink([])
    link._handle_status_update(fd_status({2: UID}, {2: 1.0}), 0.)
    check("holder of UID is ch2", link._channel_holding_card(UID_HEX), 2)
    check("unknown UID has no holder",
          link._channel_holding_card(OTHER_UID_HEX), None)
    check("all-zero UID never a holder",
          link._channel_holding_card("00000000000000"), None)
    check("empty UID never a holder", link._channel_holding_card(""), None)


async def test_normal_resolve_applies():
    print("B. normal resolve applies when the UID is on its own channel")
    link, klippy_apis, _ = load_spoollink([spool_dict(21, UID_HEX)])
    link._handle_status_update(fd_status({2: UID}, {2: 1.0}), 0.)
    await wait_for_sets(klippy_apis, 1)
    applies = ok_applies(klippy_apis, 2)
    check("one ok apply for ch2", len(applies), 1)
    check("applied spool is 21", applies[0]["info"]["SPOOL_ID"], 21)
    check("applied CARD_UID matches", applies[0]["info"]["CARD_UID"], UID)
    check("no error set for ch2", len(error_sets(klippy_apis, 2)), 0)


async def test_ordering_race_refused():
    print("C. ordering race: cross-read resolve in flight, genuine read lands")
    link, klippy_apis, http_client = load_spoollink([spool_dict(21, UID_HEX)])

    def genuine_read_lands():
        # The genuine read on ch3 lands, and ch2's live record resets —
        # exactly what filament_detect reports once its duplicate check
        # discards the cross-read. This runs inside the first spool-list
        # GET, i.e. while resolve(ch2) is still in flight.
        link._handle_status_update(fd_status({3: UID}, {2: 2.0, 3: 2.0}), 0.)

    http_client.on_first_list = genuine_read_lands
    # Cross-read on ch2 fires resolve(ch2); the genuine read lands mid-flight.
    link._handle_status_update(fd_status({2: UID}, {2: 1.0}), 0.)
    await wait_for_sets(klippy_apis, 2)
    check("no ok apply for ch2 (cross-read)", len(ok_applies(klippy_apis, 2)), 0)
    errors = error_sets(klippy_apis, 2)
    check("one error set for ch2", len(errors), 1)
    check("error names the genuine holder E4", "E4" in errors[0]["message"], True)
    applies3 = ok_applies(klippy_apis, 3)
    check("genuine ch3 still applies", len(applies3), 1)
    check("ch3 applied spool is 21", applies3[0]["info"]["SPOOL_ID"], 21)


async def test_static_refusal():
    print("D. direct resolve refused while the UID is live on another channel")
    link, klippy_apis, _ = load_spoollink([spool_dict(21, UID_HEX)])
    link._handle_status_update(fd_status({3: UID}, {3: 1.0}), 0.)
    await wait_for_sets(klippy_apis, 1)
    # SET_SPOOL_ID-style direct invocation for ch2 with the same UID.
    await link._resolve_spool(2, card_uid=UID_HEX)
    check("no ok apply for ch2", len(ok_applies(klippy_apis, 2)), 0)
    errors = error_sets(klippy_apis, 2)
    check("one error set for ch2", len(errors), 1)
    check("error names the holder E4", "E4" in errors[0]["message"], True)
    check("genuine ch3 apply untouched", len(ok_applies(klippy_apis, 3)), 1)


async def test_spool_id_only_unaffected():
    print("E. spool_id-only resolve (no card UID) is unaffected by the guard")
    link, klippy_apis, _ = load_spoollink([spool_dict(21, UID_HEX)])
    link._handle_status_update(fd_status({3: UID}, {3: 1.0}), 0.)
    await wait_for_sets(klippy_apis, 1)
    await link._resolve_spool(2, spool_id=21)
    applies = ok_applies(klippy_apis, 2)
    check("one ok apply for ch2", len(applies), 1)
    check("applied spool is 21", applies[0]["info"]["SPOOL_ID"], 21)


async def test_empty_event_clears_map():
    print("F. an empty read clears the channel's recorded UID")
    link, _, _ = load_spoollink([])
    link._handle_status_update(fd_status({2: UID}, {2: 1.0}), 0.)
    check("holder is ch2 before clear", link._channel_holding_card(UID_HEX), 2)
    link._handle_status_update(fd_status({}, {2: 2.0}), 0.)
    check("no holder after empty read", link._channel_holding_card(UID_HEX), None)


async def test_disconnect_clears_map():
    print("G. Klippy disconnect clears the recorded UIDs")
    link, _, _ = load_spoollink([])
    link._handle_status_update(fd_status({2: UID}, {2: 1.0}), 0.)
    check("holder is ch2 before disconnect",
          link._channel_holding_card(UID_HEX), 2)
    link._handle_klippy_disconnect()
    check("no holder after disconnect", link._channel_holding_card(UID_HEX), None)


async def main():
    await test_map_records_uids()
    await test_normal_resolve_applies()
    await test_ordering_race_refused()
    await test_static_refusal()
    await test_spool_id_only_unaffected()
    await test_empty_event_clears_map()
    await test_disconnect_clears_map()
    # Let any background resolve fired by a status feed finish, so no
    # task is left pending when the loop closes.
    for _ in range(100):
        await asyncio.sleep(0)
    print(f"\n{_passes} passed, {_failures} failed")
    return 1 if _failures else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
