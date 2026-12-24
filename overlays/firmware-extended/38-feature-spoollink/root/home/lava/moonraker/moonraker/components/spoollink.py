# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

# SpoolLink — bridge between Spoolman and the Snapmaker AFC/RFID stack.
#
# Runs inside Moonraker as a component. It registers the
# `spoollink_resolve_spool` and `spoollink_unlink_card` remote methods for
# the Klipper `[spoollink]` router, resolves scanned cards (or explicit spool IDs) against the
# Spoolman REST API, binds card UIDs to spools, keeps Moonraker's active
# spool in sync with the toolhead, and pushes the resolved filament info
# back into Klipper via the `spoollink/set` endpoint.
#
# Card UIDs live in one store, selected by `tag_store`: `card_uids` (the
# default), the spool extra field that works with every Spoolman version, or
# `native`, Spoolman's NFC/RFID tags from v0.27.0. Moving the links when the
# store is switched is done by `spoollink_migrate.py`.
#
# This file may be distributed under the terms of the GNU GPLv3 license.

from __future__ import annotations
import asyncio
import json
import logging
import os
import re
import time
from datetime import timezone
from email.utils import parsedate_to_datetime
from typing import TYPE_CHECKING, Any, Dict, List, Optional

if TYPE_CHECKING:
    from ..confighelper import ConfigHelper
    from .http_client import HttpClient, HttpResponse
    from .klippy_apis import KlippyAPI as APIComp

RESOLVE_METHOD = "spoollink_resolve_spool"
UNLINK_METHOD = "spoollink_unlink_card"
SET_ENDPOINT = "spoollink/set"
TAG_API_MIN_VERSION = (0, 27, 0)
# Cache entries that were not written for this long are dropped
CACHE_TTL_DAYS = 14
# Empty file in the cache directory. It marks that the entry times come from Spoolman
CACHE_CLOCK_MARKER = ".spoolman-time"


def _unquote(value: str) -> str:
    s = value.strip()
    if len(s) >= 2 and s[0] == '"' and s[-1] == '"':
        s = s[1:-1]
    return s


def _parse_card_uids(spool: dict) -> List[str]:
    raw = _unquote((spool.get("extra") or {}).get("card_uids") or "")
    return [u.strip().upper() for u in raw.split(",") if u.strip()]


def _parse_tag_uids(spool: dict) -> List[str]:
    return [str(t["uid"]).upper() for t in spool.get("tags") or []
            if t.get("uid")]


def _parse_variant(vendor: str, filament: dict) -> str:
    variant = _unquote((filament.get("extra") or {}).get("variant") or "")
    if variant:
        return variant
    return "Basic" if vendor.lower() == "snapmaker" else ""


class SpoolLink:
    def __init__(self, config: ConfigHelper) -> None:
        self.server = config.get_server()
        url = config.get("server").strip().rstrip("/")
        if "://" not in url:
            url = "http://" + url
        self._spoolman_url = url
        self._cache_dir: Optional[str] = config.get("cache_dir", None)
        # Spoolman's time from its last response: (epoch, monotonic) or None
        self._spoolman_clock: Optional[tuple] = None
        # Day (Spoolman's calendar, UTC) of the last cache expiry run
        self._expiry_day: Optional[int] = None
        self._force_generic_vendor = config.getboolean(
            "force_generic_vendor", False)
        self._tag_api: bool = config.getchoice(
            "tag_store", {"card_uids": False, "native": True}, "card_uids",
            force_lowercase=True)
        # Whether the server supports native tags: None until checked.
        self._tag_api_supported: Optional[bool] = None
        self.http_client: HttpClient = self.server.lookup_component("http_client")
        self.klippy_apis: APIComp = self.server.lookup_component("klippy_apis")

        self._channel_event_times: Dict[int, float] = {}
        self._toolhead_extruder: str = "extruder"
        self._ptc_spool_ids: List[int] = []
        self._active_spool_id: Optional[int] = None

        self._spool_usage: Dict[int, float] = {}
        self._last_filament_used = 0.0
        
        from .history import HistoryFieldData
        self.spool_usage_history = HistoryFieldData(
            "spool_usage", "spoollink", "Spool usage breakdown (mm)", "value",
            reset_callback=self._on_history_reset
        )
        history = self.server.lookup_component("history", None)
        if history is not None:
            history.register_auxiliary_field(self.spool_usage_history)


        self.server.register_remote_method(RESOLVE_METHOD, self._resolve_spool)
        self.server.register_remote_method(UNLINK_METHOD, self._unlink_card)
        self.server.register_event_handler(
            "server:klippy_ready", self._handle_klippy_ready)
        self.server.register_event_handler(
            "server:klippy_disconnect", self._handle_klippy_disconnect)
        self.server.register_event_handler(
            "spoolman:active_spool_set", self._handle_active_spool_set)

    
    def _on_history_reset(self) -> None:
        self._spool_usage.clear()
        self._last_filament_used = 0.0

    async def component_init(self) -> None:
        logging.info(
            "spoollink starting (spoolman: %s, cache: %s, "
            "force generic vendor: %s, tag store: %s)",
            self._spoolman_url, self._cache_dir or "disabled",
            self._force_generic_vendor,
            "native" if self._tag_api else "card_uids")
        await self._check_tag_api()
        await self._ensure_fields()

    # -- Klippy lifecycle ---------------------------------------------------

    async def _handle_klippy_ready(self) -> None:
        logging.info("[spoollink] Klippy ready, subscribing to objects")
        status = await self.klippy_apis.subscribe_objects({
            "filament_detect": None,
            "print_task_config": ["filament_spool_id"],
            "toolhead": ["extruder"],
            "print_stats": ["filament_used", "state"],
        }, self._handle_status_update, {})
        self._handle_status_update(status, 0.)
        self._fire(self._probe_spoolman_time())

    def _handle_klippy_disconnect(self) -> None:
        logging.info("[spoollink] Klippy disconnected")
        self._channel_event_times = {}
        self._ptc_spool_ids = []
        self._active_spool_id = None

    # -- Remote method / subscription callbacks -----------------------------

    def _handle_active_spool_set(self, payload: Dict[str, Any]) -> None:
        spool_id = payload.get("spool_id")
        if spool_id != self._active_spool_id:
            self._active_spool_id = spool_id
            logging.info("[spoollink] active spool received: spool_id=%s", spool_id)
            self._fire(self._sync_active_spool())

    def _handle_status_update(self, status: Dict[str, Any], eventtime: float) -> None:
        
        ps = status.get("print_stats")
        if ps is not None:
            if "filament_used" in ps:
                current_used = ps["filament_used"]
                delta = current_used - self._last_filament_used
                if delta > 0 and self._active_spool_id is not None:
                    self._spool_usage[self._active_spool_id] = self._spool_usage.get(self._active_spool_id, 0.0) + delta
                self._last_filament_used = current_used
            if "state" in ps:
                state = ps["state"]
                if state in ["complete", "cancelled"]:
                    self.spool_usage_history.tracker.update(dict(self._spool_usage))

        th = status.get("toolhead")
        if th is not None:
            extruder = th.get("extruder")
            if extruder is not None and extruder != self._toolhead_extruder:
                logging.info("[spoollink] toolhead extruder changed: %s → %s",
                             self._toolhead_extruder, extruder)
                self._toolhead_extruder = extruder
                self._fire(self._sync_active_spool())

        ptc = status.get("print_task_config")
        # Status updates are diffs, and Moonraker merges all components'
        # subscriptions: an update may carry other print_task_config fields
        # without filament_spool_id. Only a present field is a change.
        if ptc is not None and "filament_spool_id" in ptc:
            spool_ids = ptc.get("filament_spool_id")
            new_ids = list(spool_ids or [])
            if new_ids != self._ptc_spool_ids:
                logging.info("[spoollink] spool_ids changed: %s → %s",
                             self._ptc_spool_ids, new_ids)
                self._ptc_spool_ids = new_ids
                self._fire(self._sync_active_spool())

        fd = status.get("filament_detect")
        if fd is None:
            return
        info_list = fd.get("info", [])
        for ch, info in enumerate(info_list):
            self._handle_filament_detect_channel(ch, info)

    def _handle_filament_detect_channel(self, ch: int, info: Any) -> None:
        if not isinstance(info, dict):
            return
        event_time = info.get("CARD_EVENT_TIME") or 0
        if event_time <= self._channel_event_times.get(ch, 0):
            return
        self._channel_event_times[ch] = event_time
        uid_hex = self._uid_to_hex(info.get("CARD_UID"))
        if uid_hex:
            logging.info("[spoollink] ch%d: detected at %.3f (card %s), resolving",
                         ch, event_time, uid_hex)
            self._fire(self._resolve_spool(ch, card_uid=uid_hex))

    # -- Active spool sync --------------------------------------------------

    @staticmethod
    def _uid_to_hex(uid_raw: Any) -> str:
        if not uid_raw:
            return ""
        if isinstance(uid_raw, (list, tuple)):
            if all(b == 0 for b in uid_raw):
                return ""
            return "".join(f"{b:02X}" for b in uid_raw)
        return ""

    @staticmethod
    def _extruder_to_channel(extruder: str) -> int:
        if extruder == "extruder":
            return 0
        try:
            return int(extruder.replace("extruder", ""))
        except ValueError:
            return 0

    async def _sync_active_spool(self) -> None:
        channel = self._extruder_to_channel(self._toolhead_extruder)
        spool_id = (self._ptc_spool_ids[channel]
                    if channel < len(self._ptc_spool_ids) else 0) or 0
        if spool_id == self._active_spool_id:
            return
        logging.info("[spoollink] set active spool: channel=%d spool_id=%s → %s",
                     channel, self._active_spool_id, spool_id)
        self._active_spool_id = spool_id
        spool_mgr = (self.server.lookup_component("filaman", None) or 
                     self.server.lookup_component("spoolman", None))
        if spool_mgr is not None:
            try:
                spool_mgr.set_active_spool(spool_id or None)
            except Exception:
                self._active_spool_id = None
                raise

    # -- Klipper push -------------------------------------------------------

    async def _spoollink_set(self, channel: int, message: str,
                             info: Optional[dict] = None,
                             status: str = "ok") -> Optional[dict]:
        params: Dict[str, Any] = {
            "channel": channel, "message": message, "status": status}
        if info is not None:
            params["info"] = info
        try:
            return await self.klippy_apis._send_klippy_request(SET_ENDPOINT, params)
        except self.server.error as e:
            logging.error("[spoollink] ch%d: %s failed: %s", channel, SET_ENDPOINT, e)
            await self.klippy_apis.run_gcode(
                'RESPOND TYPE=error MSG="SpoolLink: Spoolman integration '
                'appears disabled on the printer — re-enable it via '
                'firmware-config and reboot"', None)
            return None

    # -- Task helpers -------------------------------------------------------

    def _fire(self, coro) -> "asyncio.Future":
        task = asyncio.ensure_future(coro)
        task.add_done_callback(self._task_done)
        return task

    @staticmethod
    def _task_done(task: "asyncio.Future") -> None:
        if not task.cancelled() and task.exception() is not None:
            logging.error("[spoollink] background task failed: %s",
                          task.exception(), exc_info=task.exception())

    async def _retry(self, fn, *args, retries=3, **kwargs):
        delay = 1.0
        for attempt in range(retries + 1):
            try:
                return await fn(*args, **kwargs)
            except Exception as e:
                if attempt == retries:
                    raise
                logging.debug("[spoollink] attempt %d/%d failed: %s",
                              attempt + 1, retries, e)
                await asyncio.sleep(delay)
                delay *= 2

    # -- Local cache --------------------------------------------------------

    def _cache_path(self, card_uid: str) -> Optional[str]:
        if not self._cache_dir:
            return None
        return os.path.join(self._cache_dir, f"{card_uid.upper()}.json")

    def _load_cache(self, card_uid: str) -> Optional[dict]:
        path = self._cache_path(card_uid)
        if not path:
            return None
        try:
            with open(path) as f:
                spool = json.load(f)
            logging.info("[spoollink] cache hit for card %s (spool %s)",
                         card_uid, spool.get("id"))
            return spool
        except FileNotFoundError:
            return None
        except Exception as e:
            logging.warning("[spoollink] cache read failed for %s: %s", card_uid, e)
            return None

    def _save_cache(self, card_uid: str, spool: dict) -> None:
        path = self._cache_path(card_uid)
        if not path:
            return
        try:
            os.makedirs(self._cache_dir, exist_ok=True)
            with open(path, "w") as f:
                json.dump(spool, f)
            logging.info("[spoollink] cached spool %s for card %s",
                         spool.get("id"), card_uid)
        except Exception as e:
            logging.warning("[spoollink] cache write failed for %s: %s", card_uid, e)
            return
        # Set the entry's mtime to Spoolman's time (see `_note_spoolman_time`)
        now = self._spoolman_now()
        if now is not None:
            try:
                os.utime(path, (now, now))
            except OSError as e:
                logging.warning("[spoollink] could not set mtime of cache entry "
                                "%s: %s", card_uid, e)

    def _delete_cache(self, card_uid: str) -> None:
        path = self._cache_path(card_uid)
        if not path:
            return
        try:
            os.remove(path)
        except FileNotFoundError:
            pass
        except Exception as e:
            logging.warning("[spoollink] cache delete failed for %s: %s", card_uid, e)

    # Spoolman's time, taken from the `Date` header of its responses. The
    # printer's own clock is not trusted (it may be wrong or unsynchronized), so
    # cache timestamps and expiry use this one. The monotonic clock carries it
    # forward between responses and is not affected by clock steps.
    def _note_spoolman_time(self, resp: "HttpResponse") -> None:
        # A broken header must never fail the Spoolman request it came with
        try:
            date = resp.headers.get("date")
            if not date:
                return
            parsed = parsedate_to_datetime(date)
            if parsed.tzinfo is None:
                # A zone like "-0000" gives a naive time, which is UTC here and
                # not the printer's local time
                parsed = parsed.replace(tzinfo=timezone.utc)
            stamp = parsed.timestamp()
        except Exception as e:
            logging.debug("[spoollink] ignoring Spoolman's Date header: %s", e)
            return
        self._spoolman_clock = (stamp, time.monotonic())
        # The first response of a new day on Spoolman's calendar starts an expiry
        # run, so a printer that stays up for days is cleaned up as well
        day = int(stamp // 86400)
        if day != self._expiry_day:
            self._expiry_day = day
            self._fire(self._expire_cache())

    def _spoolman_now(self) -> Optional[float]:
        if self._spoolman_clock is None:
            return None
        stamp, mono = self._spoolman_clock
        return stamp + (time.monotonic() - mono)

    # Asks Spoolman for its time. Every response carries it, and the first one
    # of a day starts the cache expiry (see _note_spoolman_time).
    async def _probe_spoolman_time(self) -> None:
        if not self._cache_dir:
            return

        async def _fetch_time() -> None:
            resp = await self.http_client.get(
                f"{self._spoolman_url}/api/v1/info", enable_cache=False)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text}")
            self._note_spoolman_time(resp)

        try:
            await self._retry(_fetch_time)
        except Exception as e:
            logging.warning("[spoollink] could not read Spoolman's time: %s", e)

    # Drops the entries that were not written for `CACHE_TTL_DAYS`, measured on
    # Spoolman's clock. Every successful scan rewrites the entry of its card and
    # sets its mtime to Spoolman's time. Nothing is dropped while Spoolman is
    # unreachable. The first run only sets the mtime of the existing entries
    # (it came from the printer clock), so their 14 days start then. The run
    # does not await anything, so it cannot interleave with a cache write, and a
    # scan never waits for it.
    async def _expire_cache(self) -> None:
        if not self._cache_dir or not os.path.isdir(self._cache_dir):
            return
        now = self._spoolman_now()
        if now is None:
            return

        try:
            names = sorted(os.listdir(self._cache_dir))
        except OSError as e:
            logging.warning("[spoollink] cache expiry: could not list the cache "
                            "directory: %s", e)
            return
        entries = []
        for name in names:
            # Only files named like a card UID are ours, anything else stays
            # untouched
            path = os.path.join(self._cache_dir, name)
            if re.fullmatch(r"[0-9A-F]+\.json", name) and os.path.isfile(path):
                entries.append((name[:-len(".json")], path))

        marker = os.path.join(self._cache_dir, CACHE_CLOCK_MARKER)
        if not os.path.exists(marker):
            # One entry that cannot be stamped must not keep the others from it,
            # or the run would repeat every day and nothing would ever expire
            stamped = 0
            for uid, path in entries:
                try:
                    os.utime(path, (now, now))
                    stamped += 1
                except OSError as e:
                    logging.warning("[spoollink] cache expiry: could not set "
                                    "mtime of %s: %s", uid, e)
            try:
                open(marker, "w").close()
            except OSError as e:
                logging.warning("[spoollink] cache expiry: could not write the "
                                "marker, the first run repeats: %s", e)
                return
            logging.info("[spoollink] cache expiry: set mtime of %d of %d entries "
                         "to Spoolman's time, the %d days start now",
                         stamped, len(entries), CACHE_TTL_DAYS)
            return

        limit = now - CACHE_TTL_DAYS * 86400
        dropped = kept = 0
        for uid, path in entries:
            try:
                if os.stat(path).st_mtime < limit:
                    logging.info("[spoollink] cache: card %s not refreshed for "
                                 "%d days, dropping it", uid, CACHE_TTL_DAYS)
                    self._delete_cache(uid)
                    if os.path.exists(path):
                        kept += 1
                    else:
                        dropped += 1
                else:
                    kept += 1
            except OSError as e:
                logging.warning("[spoollink] cache expiry failed for %s: %s", uid, e)
        logging.info("[spoollink] cache expiry: %d dropped, %d kept (ttl %d days)",
                     dropped, kept, CACHE_TTL_DAYS)

    # -- Spoolman REST ------------------------------------------------------

    # With native tags selected, checks the server supports them. Returns False
    # only for a server known to be too old, so an unreachable one is left to
    # the lookup that follows. Rechecked until supported, so upgrading
    # Spoolman needs no restart.
    async def _check_tag_api(self) -> bool:
        if not self._tag_api or self._tag_api_supported:
            return True
        try:
            resp = await self.http_client.get(
                f"{self._spoolman_url}/api/v1/info", enable_cache=False)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}")
            version = str(resp.json().get("version") or "")
        except Exception as e:
            logging.warning(
                "[spoollink] could not detect Spoolman version: %s", e)
            return True
        m = re.match(r"v?(\d+)\.(\d+)\.(\d+)", version)
        supported = bool(m) and tuple(
            int(g) for g in m.groups()) >= TAG_API_MIN_VERSION
        if not supported and self._tag_api_supported is None:
            logging.error(
                "[spoollink] tag_store is native, but Spoolman %s has no "
                "native tags (needs v0.27.0 or newer)", version or "?")
        self._tag_api_supported = supported
        return supported

    async def _ensure_fields(self) -> None:
        if not self._tag_api:
            await self._ensure_field("spool", "card_uids", "Card UIDs")
        await self._ensure_field("filament", "variant", "Variant")

    async def _ensure_field(self, entity_type: str, key: str, name: str) -> None:
        base = f"{self._spoolman_url}/api/v1/field/{entity_type}"
        try:
            resp = await self.http_client.get(base, enable_cache=False)
            if resp.status_code != 200:
                logging.warning(
                    "[spoollink] could not read custom fields for %s (HTTP %s)",
                    entity_type, resp.status_code)
                return
            fields = resp.json()
            if any(f.get("key") == key for f in fields):
                logging.info("[spoollink] field %s/%s: exists", entity_type, key)
                return
            body = {
                "name": name,
                "field_type": "text",
                "order": 1,
                "default_value": json.dumps(""),
            }
            resp = await self.http_client.post(f"{base}/{key}", body=body)
            if resp.status_code in (200, 201):
                logging.info("[spoollink] field %s/%s: created", entity_type, key)
            else:
                logging.warning(
                    "[spoollink] could not create field %s/%s: HTTP %s %s",
                    entity_type, key, resp.status_code, resp.text())
        except Exception as e:
            logging.warning(
                "[spoollink] custom fields check failed (%s/%s): %s",
                entity_type, key, e)

    async def _spoolman_get_by_id(self, spool_id: int) -> Optional[dict]:
        resp = await self.http_client.get(
            f"{self._spoolman_url}/api/v1/spool/{spool_id}", enable_cache=False)
        if resp.status_code == 200:
            self._note_spoolman_time(resp)
            return resp.json()
        if resp.status_code == 404:
            return None
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text()}")

    def _card_uids(self, spool: dict) -> List[str]:
        if self._tag_api:
            return _parse_tag_uids(spool)
        return _parse_card_uids(spool)

    async def _spoolman_find_by_card(self, card_uid: str) -> List[dict]:
        uid_upper = card_uid.upper()
        if self._tag_api:
            resp = await self.http_client.get(
                f"{self._spoolman_url}/api/v1/spool?tag={uid_upper}",
                enable_cache=False)
            if resp.status_code != 200:
                raise RuntimeError(f"HTTP {resp.status_code}: {resp.text()}")
            self._note_spoolman_time(resp)
            return resp.json()
        resp = await self.http_client.get(
            f"{self._spoolman_url}/api/v1/spool?limit=1000", enable_cache=False)
        if resp.status_code != 200:
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text()}")
        self._note_spoolman_time(resp)
        spools = resp.json()
        return [s for s in spools if uid_upper in _parse_card_uids(s)]

    # Links a native tag to the spool, taking it from another spool holding it.
    async def _spoolman_link_tag(self, spool: dict, card_uid: str) -> None:
        url = f"{self._spoolman_url}/api/v1/spool/{spool['id']}/tag"
        resp = await self.http_client.post(url, body={"uid": card_uid})
        if resp.status_code == 409:
            holder = (resp.json() or {}).get("spool_id")
            if holder is None or holder == spool["id"]:
                raise RuntimeError(f"HTTP 409: {resp.text()}")
            logging.info("[spoollink] moving tag %s from spool %s to %s",
                         card_uid, holder, spool["id"])
            await self._spoolman_unlink_tag({"id": holder}, card_uid)
            resp = await self.http_client.post(url, body={"uid": card_uid})
        if resp.status_code not in (200, 201):
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text()}")

    async def _spoolman_unlink_tag(self, spool: dict, card_uid: str) -> None:
        resp = await self.http_client.delete(
            f"{self._spoolman_url}/api/v1/spool/{spool['id']}/tag/{card_uid}")
        if resp.status_code not in (200, 204, 404):
            raise RuntimeError(f"HTTP {resp.status_code}: {resp.text()}")

    async def _spoolman_patch_card_uids(self, spool: dict, uids: List[str]) -> dict:
        encoded = json.dumps(",".join(uids))
        resp = await self.http_client.request(
            "PATCH", f"{self._spoolman_url}/api/v1/spool/{spool['id']}",
            body={"extra": {"card_uids": encoded}})
        if resp.status_code == 200:
            return resp.json()
        raise RuntimeError(f"HTTP {resp.status_code}: {resp.text()}")

    async def _spoolman_add_card_uid(self, spool: dict, card_uid: str) -> dict:
        uid_upper = card_uid.upper()
        existing = self._card_uids(spool)
        if uid_upper in existing:
            return spool
        if self._tag_api:
            await self._spoolman_link_tag(spool, uid_upper)
            return dict(spool, tags=(spool.get("tags") or []) + [{"uid": uid_upper}])
        return await self._spoolman_patch_card_uids(spool, existing + [uid_upper])

    async def _spoolman_remove_card_uid(self, spool: dict, card_uid: str) -> dict:
        uid_upper = card_uid.upper()
        existing = self._card_uids(spool)
        if uid_upper not in existing:
            return spool
        if self._tag_api:
            await self._spoolman_unlink_tag(spool, uid_upper)
            return dict(spool, tags=[t for t in spool.get("tags") or []
                                     if str(t.get("uid")).upper() != uid_upper])
        return await self._spoolman_patch_card_uids(
            spool, [u for u in existing if u != uid_upper])

    # -- Resolution ---------------------------------------------------------

    async def _unlink_card(self, channel: int, card_uid: Any = None) -> None:
        """Unbind a card from every spool holding it, so clearing a channel
        is not undone by the next scan of the same card."""
        card_uid = str(card_uid or "").upper()
        if channel is None or not card_uid.strip("0"):
            return
        if not await self._check_tag_api():
            logging.error("[spoollink] ch%d: unlink card %s skipped: Spoolman "
                          "has no native tags", channel, card_uid)
            return
        self._delete_cache(card_uid)
        try:
            spools = await self._retry(self._spoolman_find_by_card, card_uid)
        except Exception as e:
            logging.error("[spoollink] ch%d: unlink card %s failed: %s",
                          channel, card_uid, e)
            return
        for spool in spools:
            try:
                await self._retry(
                    self._spoolman_remove_card_uid, spool, card_uid)
                logging.info("[spoollink] ch%d: unbound card %s from spool %s",
                             channel, card_uid, spool["id"])
            except Exception as e:
                logging.error(
                    "[spoollink] ch%d: unbind card %s from spool %s failed: %s",
                    channel, card_uid, spool["id"], e)

    async def _resolve_spool(self, channel: int, spool_id: Any = None,
                             card_uid: Any = None) -> None:
        spool_id = spool_id or None
        card_uid = card_uid or None
        if channel is None:
            logging.error("[spoollink] resolve_spool: missing channel")
            return
        logging.debug("[spoollink] ch%d: resolve spool_id=%s card_uid=%s",
                      channel, spool_id, card_uid)
        spool_by_id = None
        spools_by_card: List[dict] = []
        spoolman_ok = True

        if card_uid is not None and not await self._check_tag_api():
            await self._spoollink_set(
                channel,
                f"SpoolLink: E{channel + 1} native tags need Spoolman "
                f"v0.27.0 or newer",
                status="error")
            return

        if spool_id is not None:
            try:
                spool_by_id = await self._retry(self._spoolman_get_by_id, spool_id)
            except Exception as e:
                logging.error("[spoollink] ch%d: fetch spool %s failed: %s",
                              channel, spool_id, e)
                spoolman_ok = False

        if card_uid is not None:
            try:
                spools_by_card = await self._retry(
                    self._spoolman_find_by_card, card_uid)
            except Exception as e:
                logging.error("[spoollink] ch%d: fetch by card failed: %s",
                              channel, e)
                spoolman_ok = False

        if len(spools_by_card) > 1:
            ids = ", ".join(f"#{s['id']}" for s in spools_by_card)
            logging.warning("[spoollink] ch%d: card %s assigned to multiple spools: %s",
                            channel, card_uid, ids)
            await self._spoollink_set(
                channel,
                f"SpoolLink: E{channel + 1} card {card_uid} "
                f"assigned to multiple spools: {ids}",
                status="error")
            return
        spool_by_card = spools_by_card[0] if spools_by_card else None
        spool = spool_by_id or spool_by_card
        cached = False
        if spool is None:
            if card_uid is not None and not spoolman_ok:
                spool = self._load_cache(card_uid)
                if spool is not None:
                    logging.warning("[spoollink] ch%d: using cached data for card %s",
                                    channel, card_uid)
            cached = spool is not None and not spoolman_ok
            if spool is None:
                if card_uid is not None:
                    if spoolman_ok:
                        self._delete_cache(card_uid)
                    await self._spoollink_set(
                        channel,
                        f"SpoolLink: E{channel + 1} no spool found for card {card_uid}",
                        status="error")
                return

        if card_uid is not None and spool_by_id is not None:
            # Unbind first: a native tag can only be linked once it is free.
            for stale in spools_by_card:
                if stale["id"] == spool_by_id["id"]:
                    continue
                try:
                    await self._retry(
                        self._spoolman_remove_card_uid, stale, card_uid)
                    logging.info("[spoollink] ch%d: unbound card %s from spool %s",
                                 channel, card_uid, stale["id"])
                except Exception as e:
                    logging.error(
                        "[spoollink] ch%d: unbind card %s from spool %s failed: %s",
                        channel, card_uid, stale["id"], e)

            if card_uid.upper() not in self._card_uids(spool_by_id):
                try:
                    spool = await self._retry(
                        self._spoolman_add_card_uid, spool_by_id, card_uid)
                    logging.info("[spoollink] ch%d: bound spool %s to card %s",
                                 channel, spool_by_id["id"], card_uid)
                except Exception as e:
                    logging.error("[spoollink] ch%d: bind spool %s failed: %s",
                                  channel, spool_by_id["id"], e)

        if card_uid is not None and spoolman_ok:
            self._save_cache(card_uid, spool)

        await self._apply_spool(channel, spool, card_uid or "", cached=cached)

    async def _apply_spool(self, channel: int, spool: dict, uid_hex: str,
                           cached: bool = False) -> None:
        spool_id = spool.get("id", 0)
        filament = spool.get("filament", {})
        material = filament.get("material", "PLA")
        vendor = (filament.get("vendor") or {}).get("name", "Generic")
        variant = _parse_variant(vendor, filament)

        if (self._force_generic_vendor
                and vendor.strip().lower() != "snapmaker"):
            vendor = "Generic"
            variant = ""

        raw_multi = filament.get("multi_color_hexes") or ""
        colors = [c.strip().upper()[:6] for c in raw_multi.split(",") if c.strip()]
        color_hex = colors[0] if colors else (filament.get("color_hex") or "FFFFFF")[:6].upper()

        color_list = colors or [color_hex]
        color_nums = len(color_list)
        while len(color_list) < 5:
            color_list.append("000000")

        card_uid = [int(uid_hex[i:i+2], 16)
                    for i in range(0, len(uid_hex), 2)] if uid_hex else []
        alpha = 0xFF
        info = {
            "VENDOR": vendor,
            "MAIN_TYPE": material,
            "SUB_TYPE": variant,
            "RGB_1": int(color_list[0], 16),
            "RGB_2": int(color_list[1], 16),
            "RGB_3": int(color_list[2], 16),
            "RGB_4": int(color_list[3], 16),
            "RGB_5": int(color_list[4], 16),
            "ALPHA": alpha,
            "ARGB_COLOR": (alpha << 24) | int(color_list[0], 16),
            "COLOR_NUMS": color_nums,
            "MULTI_MODE": 0,
            "OFFICIAL": True,
            "SKU": 0,
            "SPOOL_ID": spool_id,
            "CARD_UID": card_uid,
            "CARD_TYPE": 0,
        }

        label = f"{vendor} {material}"
        if variant:
            label += f" {variant}"
        label += f" #{color_list[0]} (spool #{spool_id}, card {uid_hex or 'none'})"
        if cached:
            label += " [cached]"
        message = f"SpoolLink: E{channel + 1} loaded {label}"

        logging.info(
            "[spoollink] ch%d: applying spool %s — %s %s%s #%s (card %s)",
            channel, spool_id, vendor, material,
            f" {variant}" if variant else "",
            color_hex, uid_hex or "none")
        reply = await self._spoollink_set(channel, message, info=info)
        if reply is not None:
            logging.info("[spoollink] ch%d: spool %s applied", channel, spool_id)


def load_component(config: ConfigHelper) -> SpoolLink:
    return SpoolLink(config)
