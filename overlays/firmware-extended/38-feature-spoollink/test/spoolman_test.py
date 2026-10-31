#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Test SpoolLink's card UID stores and its card cache against a live, empty Spoolman.

Loads the real Moonraker `spoollink` component with stubbed Moonraker parts,
and runs the real `spoollink_migrate.py` and firmware-config commands. The
server must be empty, as the test creates its own spools; `run-spoolman.sh`
starts a fresh one in Docker for each Spoolman version.

    spoolman_test.py http://localhost:7912

Spoolman v0.27.0 or newer runs the native tag tests, older servers check
that native tags are refused. Stdlib only; the firmware-config checks also
need PyYAML and are skipped without it.
"""
import argparse
import asyncio
import calendar
import importlib.util
import json
import logging
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from email.utils import parsedate_to_datetime

FEATURE_DIR = os.path.join(os.path.dirname(os.path.realpath(__file__)), "..")
OVERLAYS_DIR = os.path.join(FEATURE_DIR, "..")
COMPONENT = os.path.join(FEATURE_DIR, "root/home/lava/moonraker/moonraker/components/spoollink.py")
MIGRATE = os.path.join(FEATURE_DIR, "root/usr/local/bin/spoollink_migrate.py")
FUNCTIONS = os.path.join(FEATURE_DIR, "root/usr/local/share/firmware-config/functions")
EXTENDED_CONFIG = os.path.join(OVERLAYS_DIR, "02-firmware-config/root/usr/local/bin/extended-config.py")
FIRMWARE_CONFIG = os.path.join(OVERLAYS_DIR, "02-firmware-config/root/usr/local/bin/firmware-config.py")
EXTENDED_CFG = os.path.join(OVERLAYS_DIR, "02-firmware-config/root/usr/local/share/firmware-config/extended/extended2.cfg")

URL = ""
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


# -- Spoolman REST -------------------------------------------------------------

class Response:
    def __init__(self, status_code, data, headers=None):
        self.status_code, self._data, self.headers = status_code, data, headers or {}

    def json(self):
        return json.loads(self._data) if self._data else None

    def text(self):
        return self._data.decode() if self._data else ""


def http(method, url, body=None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return Response(resp.status, resp.read(), resp.headers)
    except urllib.error.HTTPError as e:
        return Response(e.code, e.read(), e.headers)


def api(method, path, body=None):
    resp = http(method, f"{URL}/api/v1{path}", body)
    if resp.status_code not in (200, 201, 204):
        raise RuntimeError(f"{method} {path}: HTTP {resp.status_code} {resp.text()}")
    return resp.json()


def card_uids(spool_id):
    raw = (api("GET", f"/spool/{spool_id}").get("extra") or {}).get("card_uids", "")
    return json.loads(raw) if raw else ""


def tags(spool_id):
    return sorted(t["uid"] for t in api("GET", f"/spool/{spool_id}").get("tags") or [])


# -- Moonraker stubs -----------------------------------------------------------

class HttpClient:
    async def get(self, url, enable_cache=True):
        return http("GET", url)

    async def post(self, url, body=None):
        return http("POST", url, body)

    async def delete(self, url):
        return http("DELETE", url)

    async def request(self, method, url, body=None, **kwargs):
        return http(method, url, body)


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

    def __init__(self):
        self.components = {"http_client": HttpClient(), "klippy_apis": KlippyAPI()}

    def lookup_component(self, name):
        return self.components[name]

    def register_remote_method(self, *args):
        pass

    def register_event_handler(self, *args):
        pass


class ConfigHelper:
    error = ValueError

    def __init__(self, values):
        self.values = values
        self.server = Server()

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


def load_spoollink(**config):
    spec = importlib.util.spec_from_file_location("spoollink", COMPONENT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.SpoolLink(ConfigHelper({"server": URL, **config}))


def last_set(link):
    return link.klippy_apis.sets[-1]


def migrate(store):
    result = subprocess.run([sys.executable, "-I", MIGRATE, "--host", URL, store],
                            capture_output=True, text=True)
    return result.returncode, (result.stdout.strip().splitlines() or [""])[-1]


# -- Tests ---------------------------------------------------------------------

async def test_stores(native):
    vendor = api("POST", "/vendor", {"name": "SpoolLink Test"})
    filament = api("POST", "/filament", {
        "name": "Test", "vendor_id": vendor["id"], "material": "PLA",
        "density": 1.24, "diameter": 1.75, "color_hex": "FF0000"})

    def spool(uids=""):
        body = {"filament_id": filament["id"]}
        if uids:
            body["extra"] = {"card_uids": json.dumps(uids)}
        return api("POST", "/spool", body)["id"]

    legacy = load_spoollink()
    await legacy.component_init()  # creates the card_uids field

    try:
        load_spoollink(tag_store="bogus")
        check("invalid tag_store rejected", False, True)
    except ValueError:
        check("invalid tag_store rejected", True, True)

    print("-- card_uids store")
    a, b = spool("AA01"), spool()
    await legacy._resolve_spool(0, card_uid="AA01")
    check("resolves by card", last_set(legacy)["info"]["SPOOL_ID"], a)
    if native:
        api("POST", f"/spool/{b}/tag", {"uid": "AA02"})
        await legacy._resolve_spool(0, card_uid="AA02")
        check("ignores native tags", last_set(legacy)["status"], "error")
    await legacy._resolve_spool(0, spool_id=b, card_uid="AA01")
    check("move writes card_uids only", (card_uids(a), card_uids(b), tags(b)),
          ("", "AA01", ["AA02"] if native else []))

    link = load_spoollink(tag_store="native")
    await link.component_init()
    if not native:
        print("-- native store on Spoolman without native tags")
        await link._resolve_spool(0, card_uid="AA01")
        check("card resolve errors", (last_set(link)["status"], "v0.27.0" in last_set(link)["message"]),
              ("error", True))
        check("migration to native refused", migrate("native")[0], 1)
        check("migration to card_uids is a no-op", migrate("card_uids"),
              (0, "Moved 0 card(s) to card_uids."))
        return

    print("-- migration to native")
    s1, s2 = spool("BB01,BB02"), spool("BB03")
    d1, d2 = spool("BB04"), spool("BB04")
    t1, t2 = spool("BB05"), spool()
    api("POST", f"/spool/{t2}/tag", {"uid": "BB05"})
    check("exit and summary", migrate("native"),
          (0, "Moved 4 card(s) to native tags; 2 left in place, see above."))
    check("cards tagged", (tags(s1), tags(s2), tags(b)), (["BB01", "BB02"], ["BB03"], ["AA01", "AA02"]))
    check("card_uids cleared", (card_uids(s1), card_uids(s2), card_uids(b)), ("", "", ""))
    check("card on two spools kept", (card_uids(d1), card_uids(d2), tags(d1)), ("BB04", "BB04", []))
    check("card tagged elsewhere dropped", (card_uids(t1), tags(t1), tags(t2)), ("", [], ["BB05"]))
    check("rerun succeeds", migrate("native")[0], 0)
    check("rerun changes nothing", (tags(s1), card_uids(d1)), (["BB01", "BB02"], "BB04"))

    print("-- native store")
    await link._resolve_spool(0, card_uid="BB02")
    check("resolves by tag", last_set(link)["info"]["SPOOL_ID"], s1)
    await link._resolve_spool(0, card_uid="BB04")
    check("card_uids-only card not found", last_set(link)["status"], "error")
    await link._resolve_spool(0, spool_id=s2, card_uid="BB01")
    check("move", (tags(s1), tags(s2), card_uids(s2)), (["BB02"], ["BB01", "BB03"], ""))
    await link._unlink_card(0, card_uid="BB01")
    check("unlink", tags(s2), ["BB03"])

    print("-- migration to card_uids")
    api("PATCH", f"/spool/{d1}", {"extra": {"card_uids": json.dumps("BB03")}})
    check("exit", migrate("card_uids")[0], 0)
    check("tags copied", (card_uids(s1), card_uids(s2), card_uids(t2)), ("BB02", "BB03", "BB05"))
    check("tags unlinked", (tags(s1), tags(s2), tags(t2), tags(b)), ([], [], [], []))
    check("stale card_uids entry dropped", card_uids(d1), "")
    await legacy._resolve_spool(0, card_uid="BB03")
    check("resolves by card_uids again", last_set(legacy)["info"]["SPOOL_ID"], s2)


# Runs the firmware-config commands with printer paths pointed at this
# checkout, a temporary extended2.cfg and a stubbed Moonraker init script.
def test_firmware_config(native):
    try:
        import yaml
    except ImportError:
        print("SKIP firmware-config: PyYAML not installed")
        return
    print("-- firmware-config")
    with tempfile.TemporaryDirectory() as tmp:
        cfg = os.path.join(tmp, "extended2.cfg")
        with open(EXTENDED_CFG) as src, open(cfg, "w") as dst:
            dst.write(src.read())
        config_tool = f"{sys.executable} {EXTENDED_CONFIG}"
        subprocess.run(f"{config_tool} add {cfg} spoolman host {URL}", shell=True,
                       check=True, capture_output=True)

        def localize(script):
            return (script
                    .replace("/oem/printer_data/config/extended/extended2.cfg", cfg)
                    .replace("/usr/local/bin/extended-config.py", config_tool)
                    .replace("/usr/local/bin/spoollink_migrate.py", f"{sys.executable} -I {MIGRATE}")
                    .replace("/etc/init.d/S61moonraker", "echo moonraker"))

        def run(cmd):
            return subprocess.run([cmd[0], cmd[1], localize(cmd[2])], capture_output=True, text=True)

        settings = yaml.safe_load(open(os.path.join(FUNCTIONS, "24_settings_integrations_spoolman.yaml")))
        actions = yaml.safe_load(open(os.path.join(FUNCTIONS, "29_actions_spoollink.yaml")))
        setting = settings["settings"]["integrations"]["items"]["spoolman_tag_store"]
        retry = actions["actions"]["troubleshooting"]["items"]["spoollink-retry-migration"]

        spec = importlib.util.spec_from_file_location("firmware_config", FIRMWARE_CONFIG)
        firmware_config = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(firmware_config)
        handler = object.__new__(firmware_config.FirmwareConfigHandler)

        def current():
            handler._config_cache = {}
            return handler._run_get_cmd([setting["get_cmd"][0], *map(localize, setting["get_cmd"][1:])])

        check("setting visible", (setting.get("hidden"), retry.get("hidden")), (None, None))
        check("native marked experimental", "(Experimental)" in setting["options"]["native"]["label"], True)
        handler._config_cache = {}
        check("shown with Spoolman enabled",
              [handler._visible("test", {"if": dict(e["if"], file=cfg)}) for e in (setting, retry)],
              [True, True])
        check("defaults to card_uids", current(), "card_uids")

        result = run(setting["options"]["native"]["cmd"])
        if native:
            check("switch to native", (result.returncode, current()), (0, "native"))
            check("retry", (run(retry["cmd"]).returncode, current()), (0, "native"))
        else:
            check("switch to native refused", (result.returncode, current()), (1, "card_uids"))
        check("Moonraker restarted", result.stdout.strip().splitlines()[-1], "moonraker start")
        result = run(setting["options"]["card_uids"]["cmd"])
        check("switch to card_uids", (result.returncode, current()), (0, "card_uids"))


async def settle():
    """Lets a background expiry run, started by a response, finish."""
    await asyncio.sleep(0.3)


class LogCapture:
    """Collects the log records of the root logger while active."""

    def __enter__(self):
        self.records = []
        outer = self.records

        class Handler(logging.Handler):
            def emit(self, record):
                outer.append(record)

        self.handler = Handler(level=logging.DEBUG)
        self.old_level = logging.getLogger().level
        logging.getLogger().setLevel(logging.DEBUG)
        logging.getLogger().addHandler(self.handler)
        return self.records

    def __exit__(self, *exc):
        logging.getLogger().removeHandler(self.handler)
        logging.getLogger().setLevel(self.old_level)
        return False


def spoolman_now():
    """Spoolman's own idea of the current time, from the Date header."""
    return parsedate_to_datetime(http("GET", f"{URL}/api/v1/info").headers["Date"]).timestamp()


async def test_cache(native):
    vendor = api("POST", "/vendor", {"name": "SpoolLink Cache Test"})
    filament = api("POST", "/filament", {
        "name": "Cache", "vendor_id": vendor["id"], "material": "PLA", "weight": 1000,
        "density": 1.24, "diameter": 1.75, "color_hex": "0000FF"})

    for store in ("card_uids", "native") if native else ("card_uids",):
        print(f"-- card cache, {store} store")
        prefix = "CC" if store == "card_uids" else "DD"

        def spool(uid):
            body = {"filament_id": filament["id"]}
            if store == "card_uids":
                body["extra"] = {"card_uids": json.dumps(uid)}
            spool_id = api("POST", "/spool", body)["id"]
            if store == "native":
                api("POST", f"/spool/{spool_id}/tag", {"uid": uid})
            return spool_id

        with tempfile.TemporaryDirectory() as cache:
            def path(name):
                return os.path.join(cache, name)

            def put(name, age_days):
                """Writes a cache file whose mtime is age_days behind Spoolman's time."""
                with open(path(name), "w") as f:
                    json.dump({"id": 1}, f)
                then = spoolman_now() - age_days * 86400
                os.utime(path(name), (then, then))

            def has(name):
                return os.path.exists(path(name))

            def mtime_gap(name):
                return abs(os.stat(path(name)).st_mtime - spoolman_now())

            link = load_spoollink(tag_store=store, cache_dir=cache)

            # The first run only sets the mtime of the existing entries to Spoolman's
            # time, whatever the printer clock said when they were written
            for n in ("01", "02", "03"):
                put(f"{prefix}{n}.json", 0)
                os.utime(path(f"{prefix}{n}.json"), (0, 0))
            with open(path("notes.txt"), "w") as f:
                f.write("not a cache file")
            os.utime(path("notes.txt"), (0, 0))
            await link._probe_spoolman_time()   # the first response starts the run
            await settle()
            check("first run drops nothing", [has(f"{prefix}{n}.json") for n in ("01", "02", "03")],
                  [True, True, True])
            check("first run sets mtime from Spoolman's time",
                  all(mtime_gap(f"{prefix}{n}.json") < 60 for n in ("01", "02", "03")), True)
            check("first run leaves other files alone", os.stat(path("notes.txt")).st_mtime, 0.0)
            check("first run writes the marker", has(".spoolman-time"), True)

            # Entries older than 14 days on Spoolman's clock are dropped, the printer
            # clock is wrong on purpose and plays no role
            put(prefix + "01.json", 15)
            put(prefix + "02.json", 13)
            put(prefix + "03.json", 40)
            real_time = time.time
            time.time = lambda: 0.0
            try:
                await link._expire_cache()
            finally:
                time.time = real_time
            check("older than 14 days dropped", (has(prefix + "01.json"), has(prefix + "03.json")),
                  (False, False))
            check("younger than 14 days kept", has(prefix + "02.json"), True)
            check("other files and marker left alone", (has("notes.txt"), has(".spoolman-time")),
                  (True, True))

            # The first response of a new day on Spoolman's calendar starts a run
            put(prefix + "06.json", 15)
            await link._probe_spoolman_time()
            await settle()
            check("same day: no new run", has(prefix + "06.json"), True)
            link._expiry_day -= 1               # Spoolman's date changes
            await link._probe_spoolman_time()
            await settle()
            check("new day on Spoolman starts a run", has(prefix + "06.json"), False)

            # A scan rewrites the entry and sets its mtime to Spoolman's time
            spool_id = spool(prefix + "04")
            put(prefix + "04.json", 13)
            # Spoolman reports a time three days back, so its time differs from the
            # real one and from the file system's
            fake = spoolman_now() - 3 * 86400
            link._note_spoolman_time = lambda resp: setattr(
                link, "_spoolman_clock", (fake, time.monotonic()))
            time.time = lambda: 0.0
            try:
                await link._resolve_spool(0, card_uid=prefix + "04")
            finally:
                time.time = real_time
            check("scan resolves the card", last_set(link)["info"]["SPOOL_ID"], spool_id)
            check("scan rewrites the entry", json.load(open(path(prefix + "04.json")))["id"], spool_id)
            check("scan sets mtime from Spoolman's time",
                  abs(os.stat(path(prefix + "04.json")).st_mtime - fake) < 60, True)

        # A response without a usable Date header leaves the clock alone and starts
        # no run, so nothing expires and no mtime is set
        with tempfile.TemporaryDirectory() as cache:
            plain = load_spoollink(tag_store=store, cache_dir=cache)
            for label, headers in (("missing", {}), ("empty", {"date": ""}),
                                   ("garbage", {"date": "garbage"}),
                                   ("impossible", {"date": "Tue, 99 Dec 2026 99:99:99 GMT"})):
                plain._note_spoolman_time(Response(200, b"{}", headers))
                await settle()
                check(f"{label} Date header: no clock, no run",
                      (plain._spoolman_clock, plain._expiry_day), (None, None))

        # A zone without offset ("-0000") means UTC, whatever the printer's zone is,
        # and a header that raises something unexpected does not fail the request
        with tempfile.TemporaryDirectory() as cache:
            zoned = load_spoollink(tag_store=store, cache_dir=cache)
            old_tz = os.environ.get("TZ")
            os.environ["TZ"] = "Asia/Tokyo"
            time.tzset()
            try:
                zoned._note_spoolman_time(
                    Response(200, b"{}", {"date": "Tue, 15 Dec 2026 12:00:00 -0000"}))
            finally:
                if old_tz is None:
                    del os.environ["TZ"]
                else:
                    os.environ["TZ"] = old_tz
                time.tzset()
            await settle()
            check("Date without zone offset is UTC",
                  zoned._spoolman_clock[0], float(calendar.timegm((2026, 12, 15, 12, 0, 0))))

            class Raising:
                def get(self, key, default=None):
                    raise RuntimeError("broken headers")

            raised = load_spoollink(tag_store=store, cache_dir=cache)
            try:
                raised._note_spoolman_time(Response(200, b"{}", Raising()))
                outcome = "no exception"
            except Exception as e:
                outcome = f"raised {e!r}"
            check("unexpected header error does not propagate",
                  (outcome, raised._spoolman_clock), ("no exception", None))

        # The limit is 14 days on Spoolman's clock: just under is kept, just over
        # is dropped. Entries are named like card UIDs only when upper case
        with tempfile.TemporaryDirectory() as cache:
            def edge(name, seconds_off):
                with open(os.path.join(cache, name), "w") as f:
                    json.dump({"id": 1}, f)
                then = stamp - 14 * 86400 + seconds_off
                os.utime(os.path.join(cache, name), (then, then))

            edge_link = load_spoollink(tag_store=store, cache_dir=cache)
            stamp = spoolman_now()
            edge_link._spoolman_clock = (stamp, time.monotonic())
            open(os.path.join(cache, ".spoolman-time"), "w").close()
            edge(prefix + "07.json", 60)        # a minute short of 14 days
            edge(prefix + "08.json", -60)       # a minute over 14 days
            edge("abcdef.json", -40 * 86400)    # lower case: not a card UID
            await edge_link._expire_cache()
            check("14 day limit: just under kept, just over dropped",
                  [os.path.exists(os.path.join(cache, n))
                   for n in (prefix + "07.json", prefix + "08.json")], [True, False])
            check("file not named like a card UID is left alone",
                  os.path.exists(os.path.join(cache, "abcdef.json")), True)

            # Spoolman's clock is the reference, not the system's: with a Spoolman
            # time 30 days ahead, an entry written just now is 30 days old
            stamp = spoolman_now() + 30 * 86400
            edge_link._spoolman_clock = (stamp, time.monotonic())
            for name, mtime in ((prefix + "09.json", time.time()),
                                (prefix + "10.json", stamp - 86400)):
                with open(os.path.join(cache, name), "w") as f:
                    json.dump({"id": 1}, f)
                os.utime(os.path.join(cache, name), (mtime, mtime))
            await edge_link._expire_cache()
            check("age is measured against Spoolman's time, not the system's",
                  [os.path.exists(os.path.join(cache, n))
                   for n in (prefix + "09.json", prefix + "10.json")], [False, True])

        # Names that look similar to cache entries but are not stay untouched,
        # including directories, and a file that cannot be removed is not
        # counted as dropped
        with tempfile.TemporaryDirectory() as cache:
            odd = load_spoollink(tag_store=store, cache_dir=cache)
            odd._spoolman_clock = (spoolman_now(), time.monotonic())
            open(os.path.join(cache, ".spoolman-time"), "w").close()
            os.mkdir(os.path.join(cache, "ABCD.json"))
            for name in ("README.json", "AB-CD.json", "AB CD.json", ".json"):
                with open(os.path.join(cache, name), "w") as f:
                    f.write("{}")
                os.utime(os.path.join(cache, name), (0, 0))
            with LogCapture() as records:
                await odd._expire_cache()
            names = sorted(os.listdir(cache))
            check("names that are not card UIDs and directories stay",
                  names, sorted([".spoolman-time", "ABCD.json", "README.json",
                                 "AB-CD.json", "AB CD.json", ".json"]))
            check("nothing counted as dropped",
                  [r.getMessage() for r in records if "expiry:" in r.getMessage()],
                  ["[spoollink] cache expiry: 0 dropped, 0 kept (ttl 14 days)"])

        # An entry that cannot be removed stays, and is not counted as dropped
        with tempfile.TemporaryDirectory() as cache:
            stuck = load_spoollink(tag_store=store, cache_dir=cache)
            stuck._spoolman_clock = (spoolman_now(), time.monotonic())
            open(os.path.join(cache, ".spoolman-time"), "w").close()
            with open(os.path.join(cache, prefix + "14.json"), "w") as f:
                json.dump({"id": 1}, f)
            os.utime(os.path.join(cache, prefix + "14.json"), (0, 0))
            real_remove = os.remove

            def failing_remove(path):
                raise PermissionError("not allowed")

            os.remove = failing_remove
            try:
                with LogCapture() as records:
                    await stuck._expire_cache()
            finally:
                os.remove = real_remove
            check("entry that cannot be removed is kept, not counted as dropped",
                  [r.getMessage() for r in records if "expiry:" in r.getMessage()],
                  ["[spoollink] cache expiry: 0 dropped, 1 kept (ttl 14 days)"])

        # One entry that cannot be stamped does not keep the first run from the
        # others and from writing the marker
        with tempfile.TemporaryDirectory() as cache:
            first = load_spoollink(tag_store=store, cache_dir=cache)
            first._spoolman_clock = (spoolman_now(), time.monotonic())
            for n in ("11", "12", "13"):
                with open(os.path.join(cache, f"{prefix}{n}.json"), "w") as f:
                    json.dump({"id": 1}, f)
                os.utime(os.path.join(cache, f"{prefix}{n}.json"), (0, 0))
            real_utime = os.utime

            def failing_utime(path, times=None, **kwargs):
                if str(path).endswith(prefix + "12.json"):
                    raise PermissionError("not allowed")
                return real_utime(path, times, **kwargs)

            os.utime = failing_utime
            try:
                with LogCapture() as records:
                    await first._expire_cache()
            finally:
                os.utime = real_utime
            check("first run stamps the other entries and writes the marker",
                  ([os.stat(os.path.join(cache, f"{prefix}{n}.json")).st_mtime > 0
                    for n in ("11", "12", "13")],
                   os.path.exists(os.path.join(cache, ".spoolman-time"))),
                  ([True, False, True], True))
            check("first run warns about the entry it could not stamp",
                  [r.levelname for r in records if prefix + "12" in r.getMessage()],
                  ["WARNING"])

            # An unreadable directory ends the run with a warning, not with an error
            gone = load_spoollink(tag_store=store, cache_dir=os.path.join(cache, "x"))
            gone._spoolman_clock = (spoolman_now(), time.monotonic())
            real_isdir, real_listdir = os.path.isdir, os.listdir

            def failing_listdir(path="."):
                raise PermissionError("not allowed")

            os.listdir = failing_listdir
            os.path.isdir = lambda path: True
            try:
                with LogCapture() as records:
                    await gone._expire_cache()
            finally:
                os.listdir, os.path.isdir = real_listdir, real_isdir
            check("unreadable cache directory: warning only",
                  [r.levelname for r in records], ["WARNING"])

        # A failing probe is logged as a warning and leaves the clock unset
        with tempfile.TemporaryDirectory() as cache:
            class Failing:
                async def get(self, url, enable_cache=True):
                    return Response(500, b"boom")

            failing = load_spoollink(tag_store=store, cache_dir=cache)
            failing.http_client = Failing()

            async def once(fn, *args, **kwargs):
                return await fn(*args, **kwargs)

            failing._retry = once               # no waiting between attempts
            with LogCapture() as records:
                await failing._probe_spoolman_time()
            check("failing probe: warning, clock unset",
                  ([(r.levelname, "HTTP 500" in r.getMessage()) for r in records],
                   failing._spoolman_clock), ([("WARNING", True)], None))

        # While Spoolman is unreachable, a scan is served from the cache and nothing
        # is dropped or stamped, even when Spoolman's time is known and an entry is
        # older than 14 days
        with tempfile.TemporaryDirectory() as cache:
            up = load_spoollink(tag_store=store, cache_dir=cache)
            spool_id = spool(prefix + "05")
            await up._resolve_spool(0, card_uid=prefix + "05")
            await settle()                      # the run this response started is over
            entry = os.path.join(cache, prefix + "05.json")
            old = spoolman_now() - 15 * 86400
            os.utime(entry, (old, old))
            open(os.path.join(cache, ".spoolman-time"), "w").close()

            down = load_spoollink(tag_store=store, cache_dir=cache, server="http://127.0.0.1:9")
            down._spoolman_clock = (spoolman_now(), time.monotonic())
            await down._resolve_spool(0, card_uid=prefix + "05")
            check("unreachable Spoolman: scan is served from the cache",
                  last_set(down)["info"]["SPOOL_ID"], spool_id)
            check("unreachable Spoolman: no run started and the entry stays",
                  (down._expiry_day, os.path.exists(entry), os.stat(entry).st_mtime), (None, True, old))

        # Without any Spoolman time, nothing is dropped and no mtime is set
        with tempfile.TemporaryDirectory() as cache:
            with open(os.path.join(cache, prefix + "06.json"), "w") as f:
                json.dump({"id": 1}, f)
            os.utime(os.path.join(cache, prefix + "06.json"), (0, 0))
            blind = load_spoollink(tag_store=store, cache_dir=cache, server="http://127.0.0.1:9")
            await blind._probe_spoolman_time()
            await blind._expire_cache()
            check("no Spoolman time: nothing dropped, no mtime set, no marker",
                  (os.path.exists(os.path.join(cache, prefix + "06.json")),
                   os.stat(os.path.join(cache, prefix + "06.json")).st_mtime,
                   os.path.exists(os.path.join(cache, ".spoolman-time"))), (True, 0.0, False))


def main():
    global URL
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("url", help="Spoolman URL, e.g. http://localhost:7912")
    URL = parser.parse_args().url.rstrip("/")

    version = str(api("GET", "/info").get("version") or "")
    match = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version)
    native = bool(match) and tuple(int(g) for g in match.groups()) >= (0, 27, 0)
    if api("GET", "/spool?allow_archived=true"):
        print(f"ERROR: Spoolman at {URL} has spools; the test needs an empty server")
        return 1
    print(f"Spoolman {version} at {URL}, native tags {'supported' if native else 'not supported'}")

    asyncio.run(test_stores(native))
    asyncio.run(test_cache(native))
    test_firmware_config(native)

    print(f"\n{_passes} passed, {_failures} failed")
    return 1 if _failures else 0


if __name__ == "__main__":
    sys.exit(main())
