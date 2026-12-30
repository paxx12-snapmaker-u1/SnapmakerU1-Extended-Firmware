---
title: RFID filament detection
summary: RFID tag reader, filament info, filament_detect data, tag not detected, writing tags, OpenRFID, reader power, vendor, type, colour
---
# RFID filament detection

Each of the four toolheads has a tag reader. When filament is loaded, the tag
is read into `filament_detect`; the data clears when it is removed. Detection
system, in extended2.cfg `[components] rfid`: `snapmaker` (default, Mifare
Classic 1K Snapmaker format plus OpenSpool NTAG), `openrfid` or
`openrfid-generic` (many vendors, keys for Bambu/Creality in
`/oem/printer_data/config/extended/openrfid_user.cfg`), or `external` (readers
off; a network reader pushes tags). Set in firmware-config > Snapmaker
Components > Filament Detection. Full guide: firmware/ docs, search_docs "rfid".

## Reading

`api_request GET /printer/objects/query?filament_detect`: `info[channel]` has
`VENDOR`, `MAIN_TYPE`, `SUB_TYPE`, `RGB_1`, `HOTEND_MIN_TEMP`,
`HOTEND_MAX_TEMP`, `BED_TEMP`, `CARD_UID` (a tag is present), `CARD_TYPE`
(`NTAG` or `M1`), `OFFICIAL` (true when the tag carries filament data).
This is only what the tag holds. How the printer is configured is
`print_task_config` (`filament_vendor`, `filament_type`, ... per channel):
with a Spoolman spool it follows the spool, not the tag. `get_printer_status`
shows both per tool, as `configured` and `tag`.

## Writing

`set_filament_info(channel, info)` (persistent, confirmed) or
`POST /printer/filament_detect/set {"channel": 0, "info": {...}}`.
Writable: `VENDOR`, `MAIN_TYPE` (PLA, PETG, ABS, TPU, PVA), `SUB_TYPE`
(Basic, Matte, SnapSpeed, Silk, Support, HF, 95A, 95A HF), `RGB_1..5`
(integer), `ALPHA` 0-255, `HOTEND_MIN_TEMP`, `HOTEND_MAX_TEMP`, `BED_TEMP`,
`CARD_UID`, `CARD_TYPE`, `SKU`. Unknown keys are rejected. An `info` with only
`CARD_UID` records a tag without data; a missing or empty `info` clears it.

## Console commands (user runs them)

`FILAMENT_DT_UPDATE CHANNEL=<n>` read the tag, `FILAMENT_DT_QUERY CHANNEL=<n>`
show it, `FILAMENT_DT_CLEAR CHANNEL=<n>` clear it.

## Tag not detected

- Tag must be NTAG213/215/216 or Mifare Classic 1K (ISO15693 / OpenPrintTag
  does not work), 1-3 cm from the reader, on the side next to the housing.
- A vendor tag on the spool (e.g. Bambu) interferes with a user tag; cover it
  with foil tape.
- One slot reads another's tag (slots 3 and 4): extended2.cfg `[rfid_power]
  slot34: reduced` (then restart Klipper).
- OpenRFID problems: Fluidd Logs > `openrfid.log`.
- Spool links and Spoolman: see the Spoolman feature document, if installed.
