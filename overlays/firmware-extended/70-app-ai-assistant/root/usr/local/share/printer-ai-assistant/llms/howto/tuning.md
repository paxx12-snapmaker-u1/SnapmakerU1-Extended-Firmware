# Tuning during a print

All of these are runtime changes: the printer reverts them when the print ends
(speed, flow, pressure advance and z-offset are restored to the values from
before your first change). Change one thing, then watch a few layers.

| Problem seen now | Tool | Typical step |
|---|---|---|
| First layer too squished / too thin, nozzle scraping | adjust_z_offset | +0.02 to +0.05 mm |
| First layer not sticking, gaps between lines | adjust_z_offset | -0.02 to -0.05 mm |
| Under-extrusion (gaps, weak walls) | set_flow_factor | +3 to +5 % |
| Over-extrusion (blobs, rough top) | set_flow_factor | -3 to -5 % |
| Bulging corners | set_pressure_advance | +0.005 to +0.01 |
| Gaps after corners | set_pressure_advance | -0.005 to -0.01 |
| Ringing, layer shifts, print looks rushed | set_speed_factor | 70-85 % |
| Overhangs curling, bridges sagging | set_part_fan | 100 % (slicer may override at next layer) |
| Poor layer adhesion, weak part | set_temperature | +5 °C within the filament range |
| Stringing, oozing | set_temperature | -5 °C within the filament range |

Rules of thumb:
- Z-offset matters only on the first layers. After that, leave it.
- Pressure advance is per extruder: change the one that is printing
  (active tool in get_printer_status).
- Speed and flow factors are global for all tools.
- Report the change and when it will take effect (temperature takes 10-30 s).
- If the user likes a change and wants it permanently, that belongs in the
  slicer profile or the filament profile: tell them which setting.
