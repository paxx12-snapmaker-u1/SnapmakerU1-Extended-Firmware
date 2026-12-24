---
title: AFC-Lite lanes and tools
summary: load, unload and change filament per tool T0-T3 (lane E0-E3), AFC macros LANE_UNLOAD, TOOL_UNLOAD, CHANGE_TOOL, SET_COLOR, SET_MATERIAL, SET_MAP, Fluidd and Mainsail AFC panel
---
# AFC-Lite lanes and tools

AFC-Lite maps the four toolheads to AFC lanes for the Fluidd and Mainsail
interface: T0 = lane E0 = `extruder`, T1 = E1 = `extruder1`, T2 = E2 =
`extruder2`, T3 = E3 = `extruder3`. The macros wrap the firmware's own feeding
command `AUTO_FEEDING`.

## Load and unload a tool (T0-T3, lane E0-E3)

- Unload tool n: `AUTO_FEEDING EXTRUDER=n UNLOAD=1`. The assistant's
  `unload_filament(tool)` sends exactly this (the user confirms, printer idle).
  The firmware heats the nozzle to the unload temperature, retracts the
  filament and cools down; it takes a few minutes.
- Load tool n: `AUTO_FEEDING EXTRUDER=n LOAD=1`, the assistant's
  `load_filament(tool)`. The lane must have filament detected; otherwise the
  command returns without doing anything.
- The same through the AFC macros: `LANE_UNLOAD LANE=E0` or
  `TOOL_UNLOAD LANE=E0` (unload), `CHANGE_TOOL LANE=E1` (load that lane).
  They only add a message around `AUTO_FEEDING`; there is no `/machine/code`
  endpoint and no `AUTO_FEEDING` without `EXTRUDER=`.
- The assistant does this only when the printer is idle.

## Colour, material and mapping

- `SET_COLOR LANE=E1 COLOR=FF8800FF`, `SET_MATERIAL LANE=E1 MATERIAL=PETG
  SUBTYPE=...`, `SET_MAP LANE=E1 MAP=T0` (which logical tool prints with which
  lane). Filament read from an RFID tag cannot be changed this way.
