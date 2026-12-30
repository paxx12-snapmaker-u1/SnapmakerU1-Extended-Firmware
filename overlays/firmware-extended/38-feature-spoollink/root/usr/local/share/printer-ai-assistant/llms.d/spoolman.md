---
title: Spoolman and SpoolLink
summary: spool tracking, RFID card UID to spool links, SET_SPOOL_ID, the Spoolman proxy
requires: spoolman.host
---
# Spoolman and SpoolLink

Spoolman (the user's own server, reached over HTTP) keeps the spools. SpoolLink,
built into the firmware, links RFID cards to spools and copies a spool's vendor,
material and colour to the extruder channel. Enabled in firmware-config under
Settings > Integrations > Spoolman Integration; the URL is `[spoolman] host`
in extended2.cfg (get_extended_config). User guide: firmware/spoolman.md and
firmware/nfc_spoolman_setup.md.

## What to read

- Active spool: `api_request GET /server/spoolman/spool_id`; connection:
  `GET /server/spoolman/status`.
- Spoolman's own API through Moonraker:
  `POST /server/spoolman/proxy` with
  `{"request_method": "GET", "path": "/v1/spool/4"}`. The path starts with
  `/v1` (Moonraker adds `/api`). Reads (`request_method` GET) run at once and
  return Spoolman's JSON; other methods need the user's confirmation.
- Per channel: the spool's filament is in `print_task_config` (shown as
  `configured` with `spoolman_spool` in get_printer_status); `filament_detect`
  is only the tag (`tag`, and `CARD_UID`), which can differ from the spool.
- The Filament Manager page is at `/filament/` (Spoolman button per channel).
- To create vendors, filaments and spools: llms.d/spoolman-create.md.

## Assigning a spool

G-code macro: run it with run_gcode (the user confirms), or point the user to
the Spoolman dialog in Filament Manager:

    SET_SPOOL_ID LANE=E0 SPOOL_ID=5      (or CHANNEL=0..3)

It binds the scanned card UID to the spool and applies the metadata.
`SPOOL_ID=0` clears the channel and unlinks the card.

SpoolLink resolves spools in the background: after `SET_SPOOL_ID`, a tag
scan or a Spoolman change, the spool id, `AFC_lane` and `filament_detect`
data can take up to about 500 ms to change. Read them with `api_request`
and `delay_ms: 1000`. If a value still looks old, read once more before
saying it did not change.

## Card UID storage

`[spoolman] tag_store` in extended2.cfg: `card_uids` (default; the `card_uids`
spool extra field, works with every Spoolman and app) or `native` (Spoolman
0.27+ tags; some apps do not support it). Switching moves the links with
Moonraker stopped; do not edit it casually. Failed moves are retried from
firmware-config > Troubleshooting > Retry Spoolman Tag Migration.

## Troubleshooting

- Not connected: Spoolman must be reachable from the printer over HTTP; check
  the URL includes scheme and port (`http://192.168.1.100:7912`).
- Klipper fails with `variables.cfg` not found: a leftover hand-made Spoolman
  include (`CHANGE_SPOOL` macros); the user renames it, then enables Spoolman.
- A tag resolves no spool: the card must be linked once (Assign tab, or a
  SpoolLink app); a card listed on two spools is reported, fix it in Spoolman.
- Moonraker log lines: `read_log moonraker` with contains `spoollink`.
