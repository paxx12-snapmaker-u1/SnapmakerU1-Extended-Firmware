"""Behavioural harness for #883 (Mainsail TempTooHigh on any temperature input).

Loads the ACTUAL klippy_connection.py under test (path given as argv[1])
with Moonraker-internal imports stubbed, then drives the real
``KlippyConnection._request_subscripton`` through the scenario that
produces #883, with no live printer and no flashing. Stdlib only.

    python3 test_configfile_subscription_cache_883.py <path/to/klippy_connection.py>

The bug (verified in the stock 2.1.2.159 Moonraker shipped in the Paxx
base, and in Snapmaker's u1-moonraker 2.1.0):

* Moonraker's subscription cache deliberately excludes configfile's
  "config" and "settings" (CACHE_EXCLUSIONS in klippy_connection.py).
* When a second client subscribes to printer objects, Moonraker's
  "covered" shortcut serves the response from that cache, so the second
  client gets a configfile object with NO "settings".
* Mainsail reads heater max_temp/min_temp ONLY from
  configfile.settings (TemperaturePanelListItem.vue) and falls back to
  max_temp 0 when it is absent, so every typed temperature is rejected
  with Panels.TemperaturePanel.TempTooHigh. Presets bypass the check
  (they doSend directly), console G-code bypasses it, and Fluidd falls
  back to maxTemp 500 -- which is why only Mainsail's typed input
  fails, exactly as reported in #883.

Scenario (Fluidd first, Mainsail second -- the reporters' setup):

1. Client A (Fluidd) subscribes to all objects: first subscriber, so
   Moonraker queries Klippy and A gets full configfile.settings.
2. Client B (Mainsail) subscribes to all objects: on UNPATCHED code
   Moonraker serves B from the cache, so B's configfile has no
   "settings" and Mainsail computes max_temp 0 for every heater
   (60 C bed, 250 C extruder and 50 C chamber all "too high").
   On PATCHED code B is re-queried from Klippy and gets full settings.
3. Client C subscribes WITHOUT configfile: must still be served from
   the cache (no extra Klippy query) -- the optimisation is preserved.
4. Client D subscribes to configfile ["settings"] only: patched code
   re-queries and D gets settings; unpatched code serves {} from cache.

Negative control (proves the harness catches the bug):

    python3 test_configfile_subscription_cache_883.py <UNPATCHED file> --expect-buggy

In --expect-buggy mode the assertions are inverted to the buggy values
(B's settings missing, Mainsail max_temp 0, 1 Klippy query total).
The unpatched file must PASS in that mode (bug reproduced exactly)
and FAIL in default mode; the patched file must PASS in default mode.
"""

import asyncio
import copy
import importlib.util
import sys
import types

# --------------------------------------------------------------------------
# What Klippy returns for a full printer.objects.subscribe. Heater limits
# match the U1's own config: bed max 100, extruder max 300, DragonBreath
# chamber heater max 75 (overlays/firmware-extended/37-feature-chamber-
# heater/.../dragonbreath_heater.cfg:21).
# --------------------------------------------------------------------------
FULL_STATUS = {
    "configfile": {
        "config": {
            "heater_bed": {"max_temp": 100},
            "extruder": {"max_temp": 300},
        },
        "settings": {
            "heater_bed": {"min_temp": 0, "max_temp": 100},
            "extruder": {"min_temp": 0, "max_temp": 300},
            "extruder1": {"min_temp": 0, "max_temp": 300},
            "heater_generic dragonbreath": {"min_temp": 0, "max_temp": 75},
            "printer": {"kinematics": "corexy"},
        },
        "warnings": [],
        "save_config_pending": False,
        "save_config_pending_items": {},
    },
    "print_stats": {"state": "standby", "filename": ""},
    "toolhead": {"position": [0.0, 0.0, 0.0, 0.0], "extruder": "extruder"},
    "webhooks": {"state": "ready", "state_message": "Printer is ready"},
    "heaters": {
        "available_heaters": [
            "extruder", "extruder1", "heater_bed",
            "heater_generic dragonbreath",
        ],
        "available_sensors": ["extruder", "heater_bed"],
    },
    "extruder": {"temperature": 25.0, "target": 0.0, "power": 0.0},
    "heater_bed": {"temperature": 35.0, "target": 0.0, "power": 0.0},
    "heater_generic dragonbreath": {
        "temperature": 25.0, "target": 0.0, "power": 0.0,
    },
}

ALL_OBJECTS = {name: None for name in FULL_STATUS}


def mainsail_max_temp(settings, object_name):
    """Mirror of Mainsail v2.19.0 TemperaturePanelListItem.vue:233-235.

    get max_temp() { return parseInt(this.printerObjectSettings.max_temp ?? 0) }
    """
    entry = (settings or {}).get(object_name.lower(), {})
    value = entry.get("max_temp", 0)
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


# --------------------------------------------------------------------------
# Stubs for Moonraker-internal imports of klippy_connection.py
# --------------------------------------------------------------------------
class ServerError(Exception):
    pass


def _install_stubs():
    moonraker = types.ModuleType("moonraker")
    moonraker.__path__ = []
    components = types.ModuleType("moonraker.components")
    components.__path__ = []
    utils = types.ModuleType("moonraker.utils")
    utils.ServerError = ServerError
    utils.get_unix_peer_credentials = lambda *a, **k: {}
    import json as _json

    utils.json_wrapper = _json
    common = types.ModuleType("moonraker.common")

    class KlippyState:
        DISCONNECTED = "disconnected"
        STARTUP = "startup"
        READY = "ready"
        SHUTDOWN = "shutdown"
        ERROR = "error"

        @staticmethod
        def from_string(s, *a, **k):
            return s

    common.KlippyState = KlippyState
    common.RequestType = object
    common.WebRequest = object
    common.APITransport = object
    common.BaseRemoteConnection = object
    sys.modules["moonraker"] = moonraker
    sys.modules["moonraker.components"] = components
    sys.modules["moonraker.utils"] = utils
    sys.modules["moonraker.common"] = common


def load_connection(path):
    _install_stubs()
    spec = importlib.util.spec_from_file_location(
        "moonraker.components.klippy_connection", path
    )
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


# --------------------------------------------------------------------------
# Fake transport / server / request surface for _request_subscripton
# --------------------------------------------------------------------------
class FakeConn:
    def __init__(self, name):
        self.name = name
        self.transport_type = "websocket"


class FakeServer:
    def send_event(self, *args, **kwargs):
        pass

    def error(self, msg, *args, **kwargs):
        raise ServerError(msg)


class FakeRequest:
    def __init__(self, conn, objects):
        self._conn = conn
        self._objects = objects

    def get_args(self):
        return {"objects": self._objects}

    def get_subscribable(self):
        return self._conn

    def get_endpoint(self):
        return "printer.objects.subscribe"


class Harness:
    """Drives the REAL _request_subscripton with a fake Klippy behind it."""

    def __init__(self, path):
        mod = load_connection(path)
        self.conn_cls = mod.KlippyConnection
        self.obj = self.conn_cls.__new__(self.conn_cls)
        self.obj.subscription_lock = asyncio.Lock()
        self.obj.subscriptions = {}
        self.obj.subscription_cache = {}
        self.obj._last_eventtime = 0.0
        self.obj.server = FakeServer()
        self.query_count = 0

        async def fake_request_standard(web_request, timeout=None):
            self.query_count += 1
            return {"status": copy.deepcopy(FULL_STATUS), "eventtime": 1234.5}

        self.obj._request_standard = fake_request_standard

    async def subscribe(self, conn, objects):
        req = FakeRequest(conn, objects)
        return await self.obj._request_subscripton(req)


def check(cond, label, failures):
    print(("PASS " if cond else "FAIL ") + label)
    if not cond:
        failures.append(label)


async def run_scenario(path):
    h = Harness(path)
    fluidd = FakeConn("fluidd")
    mainsail = FakeConn("mainsail")
    other = FakeConn("no-configfile-client")
    fields_only = FakeConn("settings-only-client")

    res_a = await h.subscribe(fluidd, dict(ALL_OBJECTS))
    res_b = await h.subscribe(mainsail, dict(ALL_OBJECTS))
    queries_after_b = h.query_count
    res_c = await h.subscribe(
        other, {"print_stats": None, "toolhead": None}
    )
    queries_after_c = h.query_count
    res_d = await h.subscribe(fields_only, {"configfile": ["settings"]})
    queries_after_d = h.query_count

    return {
        "a_settings": res_a["status"].get("configfile", {}).get("settings"),
        "b_settings": res_b["status"].get("configfile", {}).get("settings"),
        "c_status": res_c["status"],
        "d_settings": res_d["status"].get("configfile", {}).get("settings"),
        "queries_after_b": queries_after_b,
        "queries_after_c": queries_after_c,
        "queries_after_d": queries_after_d,
        "query_count": h.query_count,
    }


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        return 2
    path = sys.argv[1]
    expect_buggy = "--expect-buggy" in sys.argv[2:]
    out = asyncio.run(run_scenario(path))
    failures = []

    a = out["a_settings"] or {}
    b = out["b_settings"] or {}
    d = out["d_settings"] or {}

    if expect_buggy:
        # The bug, reproduced exactly on unpatched code.
        check(out["a_settings"] is not None
              and a.get("heater_bed", {}).get("max_temp") == 100,
              "buggy: first subscriber (Fluidd) still gets full settings", failures)
        check(out["b_settings"] is None,
              "buggy: second subscriber (Mainsail) gets NO configfile.settings", failures)
        check(mainsail_max_temp(b, "heater_bed") == 0,
              "buggy: Mainsail max_temp for heater_bed is 0", failures)
        check(mainsail_max_temp(b, "extruder") == 0,
              "buggy: Mainsail max_temp for extruder is 0", failures)
        check(mainsail_max_temp(b, "heater_generic dragonbreath") == 0,
              "buggy: Mainsail max_temp for chamber heater is 0", failures)
        check(60 > mainsail_max_temp(b, "heater_bed"),
              "buggy: 60C bed set is rejected as TempTooHigh", failures)
        check(out["query_count"] == 1,
              "buggy: only 1 Klippy query total (2nd subscribe served from cache)", failures)
        check(out["d_settings"] is None,
              "buggy: settings-only subscriber gets no settings either", failures)
    else:
        # The fix: every configfile subscriber gets live settings, and the
        # cache optimisation survives for subscriptions without configfile.
        check(out["a_settings"] is not None
              and a.get("heater_bed", {}).get("max_temp") == 100,
              "first subscriber (Fluidd) gets full settings", failures)
        check(out["b_settings"] is not None
              and b.get("heater_bed", {}).get("max_temp") == 100
              and b.get("extruder", {}).get("max_temp") == 300
              and b.get("heater_generic dragonbreath", {}).get("max_temp") == 75,
              "second subscriber (Mainsail) gets full settings (bed 100 / extruder 300 / chamber 75)", failures)
        check(mainsail_max_temp(b, "heater_bed") == 100,
              "Mainsail max_temp for heater_bed is 100", failures)
        check(60 <= mainsail_max_temp(b, "heater_bed"),
              "60C bed set passes Mainsail's TempTooHigh check", failures)
        check(250 <= mainsail_max_temp(b, "extruder"),
              "250C extruder set passes Mainsail's TempTooHigh check", failures)
        check(50 <= mainsail_max_temp(b, "heater_generic dragonbreath"),
              "50C chamber set passes Mainsail's TempTooHigh check", failures)
        check(out["queries_after_b"] == 2,
              "Mainsail subscribe re-queries Klippy (2 queries after A+B)", failures)
        check(out["queries_after_c"] == out["queries_after_b"],
              "subscription without configfile is still served from cache (no extra query)", failures)
        check("print_stats" in out["c_status"] and "toolhead" in out["c_status"],
              "cache-served subscriber still gets its objects", failures)
        check(out["d_settings"] is not None
              and d.get("heater_bed", {}).get("max_temp") == 100,
              "settings-only subscriber gets settings (field-scoped request)", failures)
        check(out["query_count"] == 3,
              "3 Klippy queries total (A + B + D; C from cache)", failures)

    print(f"\n{len(failures)} failure(s)")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
