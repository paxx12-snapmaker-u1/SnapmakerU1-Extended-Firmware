# Filament and toolheads

## Load and unload filament (T0-T3)

- Unload tool n: unload_filament(tool) = `AUTO_FEEDING EXTRUDER=n UNLOAD=1`.
  Load: load_filament(tool) = `AUTO_FEEDING EXTRUDER=n LOAD=1`. Both ask the
  user to confirm, only when the printer is idle; the firmware heats the nozzle
  itself. Loading needs filament detected in the lane. AFC-Lite macros
  (LANE_UNLOAD, CHANGE_TOOL) wrap the same command.

## Toolheads and filament data

- Four toolheads: T0..T3 = Klipper extruders extruder, extruder1, extruder2,
  extruder3. The active one is `active_tool` in get_printer_status.
- Filament per channel, in get_printer_status under each extruder:
  `configured` is how the printer is set up (print_task_config: from the
  RFID tag, the Spoolman spool or set by hand), and what slicing, printing
  and Spoolman use. `tag` is only what the RFID tag holds (filament_detect).
  With a Spoolman spool they can differ: the spool decides, not the tag.
  Hotend temperature changes outside the tag's range ask the user first,
  when the tag matches the configured type.
- Changing filament data is a lasting change: set_filament_info, only when
  the user asks (e.g. "T2 is actually PETG").
- Spoolman (if configured): api_request GET /server/spoolman/spool_id,
  or POST /server/spoolman/proxy with {"request_method": "GET",
  "path": "/v1/spool"}. See reference/http-api.md.
