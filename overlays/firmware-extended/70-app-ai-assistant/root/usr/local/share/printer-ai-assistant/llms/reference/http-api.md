# HTTP API (api_request)

api_request goes to this printer's own web server (the one serving Fluidd or
Mainsail). Only the endpoints listed below exist for it: anything else is
refused at once, before the user is asked. GET runs immediately, and so does
a Spoolman read (`POST /server/spoolman/proxy` with `request_method` GET).
Other POST/DELETE need the user's confirmation and a `reason`; the card then
shows the result or the HTTP error. Every response comes back with its status,
size and body. Responses over 30 kB are cut: query only the fields you need.

## Moonraker (https://moonraker.readthedocs.io/en/latest/web_api/)

| Request | What |
|---|---|
| GET /printer/info | Klipper state and version |
| GET /printer/objects/list | All Klipper objects |
| GET /printer/objects/query?print_stats&extruder=temperature,target | Query objects (fields optional) |
| GET /server/files/list?root=gcodes | G-code files |
| GET /server/files/metadata?filename=<path> | Slicer metadata of a file |
| GET /server/history/list?limit=10 | Recent print jobs and their results |
| GET /server/history/totals | Totals |
| GET /server/files/config/<file> | Read a config file |
| GET /machine/system_info | CPU, memory, network |
| GET /machine/proc_stats | Load, memory, CPU temperature |
| GET /server/webcams/list | Cameras |
| POST /printer/gcode/script {"script": "..."} | Same as run_gcode (same card and warnings). There is no /machine/code |
| POST /printer/print/pause, /resume, /cancel | Print control |
| POST /printer/filament_detect/set {"channel": 0, "info": {...}} | Filament data of a channel (U1) |

## Spoolman (only when configured)

| Request | What |
|---|---|
| GET /server/spoolman/status | Connected? |
| GET /server/spoolman/spool_id | Active spool |
| POST /server/spoolman/proxy {"request_method": "GET", "path": "/v1/spool"} | Any Spoolman API call |

## Firmware Config (/firmware-config/api/)

| Request | What |
|---|---|
| GET /firmware-config/api/status | Firmware version, slot, device |
| GET /firmware-config/api/settings | Every setting: label, current value, options |
| POST /firmware-config/api/settings/<key>/<option> | Change a setting (some take JSON inputs; restarts services) |

Remote access, login, SSH, VPN, cloud and the assistant's own settings cannot
be changed. Firmware upgrades and troubleshooting actions are not available.

## Camera

| Request | What |
|---|---|
| GET /webcam/snapshot.jpg | Internal camera (also get_camera_snapshot) |
| GET /webcam2/snapshot.jpg | USB camera |
