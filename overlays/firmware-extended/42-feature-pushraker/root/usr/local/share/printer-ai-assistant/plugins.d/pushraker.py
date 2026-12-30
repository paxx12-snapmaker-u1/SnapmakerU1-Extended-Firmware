# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12

"""Push notifications (pushraker), for ai-assistant (plugins.d): read and change its
settings and send a test notification, through the API its settings page uses
(/server/pushraker/). Tokens and passwords are never read back: only whether one
is stored. api_request cannot reach pushraker, so every change is confirmed here."""

BASE = "/server/pushraker"
PAGE = "/notifications/"
# stored write-only: the API answers "" and a has_<key> flag
SECRETS = ("secret", "email_password", "webhook_url")
# in the API's answer, but not settings: the page's own data
NOT_SETTINGS = {"meta", "format", "browser_timezone", "has_secret", "has_email_password", "has_webhook_url"}


def ntfy_view(conf):
    """Where an ntfy topic's notifications can be read in a browser: the server's web
    app opens the topic at <server>/<topic>."""
    server, topic = str(conf.get("server") or "").rstrip("/"), str(conf.get("topic") or "").strip("/")
    if conf.get("provider") != "ntfy" or not (server.startswith(("http://", "https://")) and topic):
        return None
    return {"url": f"{server}/{topic}",
            "note": ("needs the ntfy login or token" if conf.get("auth") not in (None, "", "none") else
                     "the same topic in the ntfy phone app shows them there")}


def compact(conf, status):
    """What the model needs from the settings (the page's 39 kB answer, without
    its labels, help texts and template editor data)."""
    meta = conf.get("meta") or {}
    labels = {r.get("id"): r for r in meta.get("rows") or []}
    rows = {}
    for rid, row in (conf.get("rows") or {}).items():
        info = labels.get(rid) or {}
        if info.get("hidden") or info.get("available") is False:
            continue
        rows[rid] = {"label": info.get("label", rid), "enabled": row.get("enabled"),
                     "priority": row.get("priority"), "email": row.get("email")}
    settings = {k: v for k, v in conf.items()
                if k not in NOT_SETTINGS and k not in SECRETS and k not in ("rows", "templates", "custom")}
    out = {"summary": status.get("summary") or meta.get("summary"),
           "version": status.get("version"),
           "page": PAGE,
           "settings": settings,
           "stored": {k: bool(conf.get("has_" + k)) for k in SECRETS},
           "rows": rows,
           "templates_changed": sorted((conf.get("templates") or {}).keys()),
           "custom": [c.get("name") for c in conf.get("custom") or [] if isinstance(c, dict)],
           "choices": {"provider": meta.get("providers"), "priority": meta.get("priorities"),
                       "camera": sorted(meta.get("cameras") or {})}}
    view = ntfy_view(conf)
    if view:
        out["ntfy_view"] = view
    return out


def register(ctx):
    ToolError = ctx.ToolError
    # the tools below are the only way in: no token through api_request, every change confirmed
    ctx.deny_path(BASE + "/")
    ctx.deny_path("/server/push_notifications/")  # pushraker 0.1's name for the same API

    def view():
        return compact(ctx.mr.get(BASE + "/config") or {}, ctx.mr.get(BASE + "/status") or {})

    def get_notifications():
        return view()
    ctx.add_tool("get_notifications", "read",
                 "The push notification settings (pushraker): whether they are on, the service (ntfy, Gotify, "
                 "Pushover, Telegram, Discord), email and webhook, and which events notify (rows) with their "
                 "priority. Tokens and passwords are never shown, only whether one is stored. The settings "
                 f"page is {PAGE}.", handler=get_notifications)

    def set_notifications(settings, reason=""):
        if not isinstance(settings, dict) or not settings:
            raise ToolError("settings: an object with the fields to change, as get_notifications names them")
        current = ctx.mr.get(BASE + "/config") or {}
        known = (set(current) - NOT_SETTINGS) | set(SECRETS) | {"forget"}
        unknown = sorted(set(settings) - known)
        if unknown:
            raise ToolError(f"Unknown fields: {', '.join(unknown)}. Fields: {', '.join(sorted(known))}")
        if any(k in settings for k in ("templates", "custom")):
            raise ToolError(f"Templates and custom notifications are edited on the settings page: [Push "
                            f"Notifications]({PAGE})")
        changes = {}
        for key, value in settings.items():
            if key == "rows" and isinstance(value, dict):
                for rid, row in value.items():
                    old = (current.get("rows") or {}).get(rid)
                    if old is None:
                        raise ToolError(f"Unknown row {rid}. Rows: {', '.join(sorted(current.get('rows') or {}))}")
                    for field, v in (row or {}).items():
                        if old.get(field) != v:
                            changes[f"rows.{rid}.{field}"] = f"{old.get(field)} -> {v}"
            elif key in SECRETS:
                changes[key] = "(new value)" if value else "(unchanged)"
            elif current.get(key) != value:
                changes[key] = f"{current.get(key)!r} -> {value!r}"
        if not changes:
            return {"unchanged": True, **view()}
        ctx.confirm("Change the push notification settings: " + ", ".join(
            f"{k}: {v}" for k, v in list(changes.items())[:8]) + (" ..." if len(changes) > 8 else ""),
            {"changes": changes, "reason": str(reason or "")[:300]})
        result = ctx.act(lambda: ctx.mr.post(BASE + "/config", settings, timeout=60))
        out = view()
        notes = (result or {}).get("notes") if isinstance(result, dict) else None
        if notes:
            out["notes"] = notes
        return out
    ctx.add_tool("set_notifications", "persistent",
                 "Change push notification settings (pushraker) with its API: give only the fields to "
                 "change; the rest are kept, stored tokens too. Turn notifications on with enabled true "
                 "and the service with push_enabled true. rows: {id: {enabled, priority, email}}. "
                 "Saving checks the settings and applies them at once. Then ask whether to send a test "
                 "notification (test_notification). "
                 "With ntfy, the result's ntfy_view is where the notifications can be read: give it as a link.",
                 {"settings": {"type": "object", "description": "Fields to change, named as in get_notifications"
                               " (settings, rows), plus secret, email_password or webhook_url"},
                  "reason": {"type": "string", "description": "Why; shown to the user"}},
                 ["settings"], set_notifications)

    def test_notification():
        conf = ctx.mr.get(BASE + "/config") or {}
        if not conf.get("enabled"):
            raise ToolError("Notifications are off: set them up with set_notifications first, or on "
                            f"[Push Notifications]({PAGE}).")
        summary = (ctx.mr.get(BASE + "/status") or {}).get("summary") or "the saved settings"
        ctx.confirm(f"Send a test notification ({summary})?",
                    {"note": "Sent to every service set up, at the highest priority, with a camera snapshot "
                             "when a camera is chosen."})
        return ctx.act(lambda: ctx.mr.post(BASE + "/test", {}, timeout=90))
    ctx.add_tool("test_notification", "confirm",
                 "Send a test notification with the saved settings to every service, email and webhook set "
                 "up. Returns what was sent and any error (wrong token, no internet).",
                 handler=test_notification)
