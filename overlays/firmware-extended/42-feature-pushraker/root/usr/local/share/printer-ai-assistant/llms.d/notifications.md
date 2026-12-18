---
title: Push notifications (pushraker)
summary: set up and test print, progress, error and filament notifications (ntfy, Pushover, Gotify, Telegram, Discord, email, webhook)
---
# Push notifications (pushraker)

pushraker is a Moonraker component built into the firmware. It sends print
started/complete/cancelled, progress, error and filament messages with camera
snapshots. Nothing is sent until a service is set up.

## Set up through the API (preferred)

Use the tools, not the page: `get_notifications` reads the settings,
`set_notifications` changes them (confirmed by the user), `test_notification`
sends a test when the user wants one. Give only the fields to change; the rest and stored tokens are kept.

1. `get_notifications`: current settings, `stored` (which tokens are saved; they
   are never shown) and `rows` (events).
2. Ask the user for what the service needs, then `set_notifications` with
   `enabled: true`, `push_enabled: true` and:

| Service | Fields |
| --- | --- |
| ntfy | `provider: ntfy`, `server` (default `https://ntfy.sh`), `topic`; a protected topic: `auth: token` and `secret`, or `auth: basic`, `username`, `secret` |
| Pushover | `provider: pushover`, `pushover_user`, `secret` (app token), optional `pushover_device` |
| Gotify | `provider: gotify`, `gotify_server`, `secret` (app token); text only |
| Telegram | `provider: telegram`, `secret` (bot token), `telegram_chat` (empty: taken from a message sent to the bot in the last 24 h) |
| Discord | `provider: discord`, `secret` (channel webhook URL); a DM: `discord_dm`, `secret` (bot token), `discord_user` |
| Email | `email_enabled: true`, `email_host`, `email_port`, `email_security` (`starttls`, `ssl`, `none`), `email_username`, `email_password`, `email_from`, `email_to` |
| Webhook | `webhook_enabled: true`, `webhook_url` |

   On ntfy.sh, anyone who knows the topic reads it: suggest a long random one.
   Ask whether to attach a camera snapshot: `camera` is one of `choices.camera`
   (empty: none; Gotify is text only). Events: `rows: {complete: {enabled:
   true, priority: "high"}}`; priorities `min` to `max`. Saving checks the
   settings and applies them at once; `notes` says what it found.
3. Ask whether to send a test notification. If yes, `test_notification`, then
   ask whether it arrived. With ntfy, link `ntfy_view.url`: the notifications
   in a browser (or the same topic in the app).

## Test

`test_notification` sends to every service set up, at the highest priority,
with a snapshot when `camera` is set, and returns what was sent or the error.
Nothing arrived: wrong topic or token (the phone app must subscribe to the same
`server` and `topic`), no internet on the printer (cloud services need it; a
LAN ntfy or Gotify does not), or the phone's notification settings. Send errors
during prints: `read_log moonraker` with contains `pushraker`. A missing event:
its row is off, or its conditions in the template editor filter it.

## Web UI

Asked where the page is, or for templates, custom notifications, backups:
link [Push Notifications](/notifications/) (also Firmware Config > Links).

## Files

- `printer_data/config/pushraker.conf` (settings) and
  `printer_data/pushraker.secrets` (tokens, not readable).
- `[pushraker]` in `extended/moonraker/05_pushraker.cfg`; print hooks in
  `extended/klipper/05_pushraker.cfg`.
- Guide (cannot be fetched: give the link): https://github.com/noon92/pushraker/blob/main/docs/guide.md
