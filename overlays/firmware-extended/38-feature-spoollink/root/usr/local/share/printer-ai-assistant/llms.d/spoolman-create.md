---
title: Creating spools in Spoolman
summary: create or change Spoolman vendors, filaments and spools through the Moonraker proxy; SpoolmanDB filament data
requires: spoolman.host
---
# Creating spools in Spoolman

All through `POST /server/spoolman/proxy`; each write needs the user's
confirmation, so collect the details first and create in as few calls as
possible. The JSON to send goes in `body`, a query string in `query`:

    {"request_method": "POST", "path": "/v1/spool", "body": {...}}
    {"request_method": "GET", "path": "/v1/filament", "query": "vendor.name=Prusament&material=PETG"}

A spool belongs to a filament, a filament to a vendor. Reuse what exists:

1. Find the vendor: GET `/v1/vendor` with `query` `name=Prusament`. Create it
   if missing: POST `/v1/vendor` `{"name": "Prusament", "empty_spool_weight": 200}`.
2. Find the filament: GET `/v1/filament` with `query`
   `vendor.id=3&material=PETG` (also `name=`, `color_hex=`). Create it if
   missing: POST `/v1/filament`, required `density` (g/cm³: PLA 1.24, PETG 1.27,
   ABS 1.04, ASA 1.07, TPU 1.21) and `diameter` (1.75); usually also `name`
   ("Prusa Orange"), `vendor_id`, `material`, `color_hex` (`FF8000`, no `#`),
   `weight` (net filament grams, 1000), `spool_weight` (empty spool grams),
   `settings_extruder_temp`, `settings_bed_temp`, `price`. Ask the user for
   values you do not know, such as the colour and the empty spool weight.
   Filament database: SpoolmanDB, https://github.com/Donkie/SpoolmanDB
   (per vendor in `filaments/<vendor>.json`; all of it, about 6 MB, at
   https://donkie.github.io/SpoolmanDB/filaments.json). Spoolman serves the
   same list at GET `/v1/external/filament`, too long to read through the
   proxy (cut at 30 KB). Point the user to it, or to Spoolman's own form
   (Filaments > Create > Import from External), which fills the fields.
3. Create the spool: POST `/v1/spool` with `filament_id`, and optionally
   `initial_weight` (net grams when full), `spool_weight`, `remaining_weight`
   or `used_weight` (only one of the two), `location`, `lot_nr`, `comment`,
   `price`. The answer is the new spool with its `id`.

Other writes: PATCH `/v1/spool/{id}` with the fields to change, PUT
`/v1/spool/{id}/use` `{"use_weight": 12.5}` to subtract grams, DELETE
`/v1/spool/{id}`; the same for `/v1/filament/{id}` and `/v1/vendor/{id}`.
Prefer `"archived": true` over deleting a spool. Values in `extra` are JSON
text, such as `{"extra": {"note": "\"dry first\""}}`. Do not edit
`card_uids` by hand; link a card with `SET_SPOOL_ID` (llms.d/spoolman.md), which also puts
a new spool in use. SpoolLink applies changes in the background, so read the
result with `delay_ms: 1000` (llms.d/spoolman.md).

Reading spools and `SET_SPOOL_ID`: llms.d/spoolman.md.
