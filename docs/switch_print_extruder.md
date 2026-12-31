---
title: Switch Print Toolhead
---

# Switch print toolhead

`SWITCH_PRINT_EXTRUDER` moves a running print to another toolhead by hand,
for example to finish a white PETG print from a second white PETG spool
before the first one runs out.

```gcode
SWITCH_PRINT_EXTRUDER EXTRUDER=1
```

Send it from the Fluidd or Mainsail console while the print is printing or
paused. The command:

1. Pauses the print if it is printing. The pause parks the toolhead as a
   normal pause does.
2. Gives the new toolhead the temperature of the old one and turns the old
   one off.
3. Maps every color the old toolhead printed to the new one, for the rest of
   the print.
4. Resumes the way the stock auto-refill does after a runout: it changes the
   toolhead, loads and purges the filament, wipes the nozzle and continues.

It uses the same steps as the stock auto-refill
(`INNER_AUTO_REPLENISH_FILAMENT`), with the toolhead given instead of picked
by filament and color.

## Parameters

| Parameter | Description |
|-----------|-------------|
| `EXTRUDER` | The toolhead to continue on, `0` to `3` (T1 to T4 on the screen) |
| `FORCE` | `1` allows a toolhead with another filament type. The new toolhead still gets the old one's temperature |

## When it refuses

The command changes nothing and reports an error when:

- no print is running, or the print is ending
- filament is being loaded or unloaded
- the toolhead is the one already printing
- the toolhead has another nozzle diameter or nozzle type
- the toolhead has no filament, or its filament is not loaded
- the filament type differs and `FORCE=1` is not given
- the print does not pause, for example inside an excluded object
