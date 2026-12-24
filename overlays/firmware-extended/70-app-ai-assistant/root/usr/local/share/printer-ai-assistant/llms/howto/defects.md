# Diagnosing print defects

Always look first: get_camera_snapshot, then get_printer_status. Describe what
you see before you change anything. If the camera view is ambiguous, ask.

| Symptom | Likely causes | Now (this print) | Next time |
|---|---|---|---|
| Spaghetti / detached part | lost adhesion, collision | pause_print, tell the user; cancel only if they ask | clean bed, brim, z-offset, bed temp |
| Blob on nozzle | under-adhesion, oozing | pause_print and ask the user to check | lower temp, wipe/prime settings |
| First layer lifting at corners (warping) | bed temp, draft, adhesion | raise bed temp a little, lower fan | enclosure/brim, bed adhesive |
| Layer shift | collision, too fast/accel, belt | set_speed_factor 70-80 % | check belts, reduce accel |
| Stringing | temperature, retraction, wet filament | -5 °C | dry filament, retraction tuning |
| Under-extrusion | clog, wet filament, too fast, temp low | +flow, -speed, +5 °C | dry filament, check nozzle |
| Elephant foot | z too low on layer 1, bed too hot | (after layer 1 nothing to do) | z-offset up, lower bed temp |
| Toolchange ooze / wrong colour | prime/wipe | — | prime tower, purge volumes |

Logs: read_log(log="klippy", contains="error") for Klipper errors, e.g.
thermal faults, MCU timeouts, "Move out of range".
