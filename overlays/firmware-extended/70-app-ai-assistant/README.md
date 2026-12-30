# 70-app-ai-assistant: Ask AI

The Snapmaker U1 part of Ask AI. The daemon and the panel are
[ai-assistant](https://github.com/paxx12/ai-assistant), built in from
`deps/ai-assistant`; this overlay connects them to the firmware. User guide:
[docs/ai_assistant.md](../../../docs/ai_assistant.md).

## Layout

| Path | What |
| --- | --- |
| `pre-scripts/01-install-ai-assistant.sh` | `make install` of `deps/ai-assistant`: `/usr/local/share/ai-assistant`, `/usr/local/bin/ai-assistant` |
| `scripts/01-install-ai-assistant.sh` | copies `docs/*.md` into `llms/firmware/` and checks that the daemon starts with the image's Python |
| `root/etc/init.d/S99ai-assistant` | reads `[ai_assistant]` in `extended2.cfg` and starts the daemon with every setting on its command line; links the nginx snippet that injects the button |
| `root/etc/nginx/fluidd.d/ai-assistant.conf` | `/assistant/` (the panel), `/assistant/inject.js`, `/assistant/llms*` and `/assistant/api/` behind Moonraker's login |
| `root/usr/local/share/printer-ai-assistant/inject.js` | the Ask AI button (Fluidd and Mainsail top bar, a corner elsewhere), the panel's iframe, resize and pin, and the page context (`window.__askAI`) |
| `…/nginx-inject.conf` | the `sub_filter` that adds `inject.js` to every page |
| `…/plugins.d/u1.py` | the U1 plugin: the toolheads' motion commands, the filament of each tool, `load_filament` and `unload_filament` (`AUTO_FEEDING`), `requires:` of drop-ins against `extended2.cfg` |
| `…/llms/` | `llms.txt`, the U1 rules (`prompt.md`, `--prompt`) and the how-to and reference documents |
| `…/setup.sh` | Firmware Config > Integrations > Ask AI, and the wipe action |
| `root/usr/local/share/firmware-config/functions/` | the setting (Integrations) and the Services actions |

Other overlays add feature documents to
`/usr/local/share/printer-ai-assistant/llms.d/` (`--docs-d`) and their own
plugin to `/usr/local/share/printer-ai-assistant/plugins.d/` (`--plugins-d`).
The daemon loads every plugin there; one that fails is left out and logged in
`ai-assistant.log`. Their tools are offered in the chat and over MCP.

| Overlay | Plugin | What |
| --- | --- | --- |
| `02-firmware-config` | `firmware_config.py` | the Firmware Config API (settings only, protected settings refused), `get_extended_config`, `set_extended_config` |
| `13-patch-rfid` | `rfid.py` | `set_filament_info` (`/printer/filament_detect/set`) |
| `31-feature-afc-lite` | `afc_lite.py` | `LANE_UNLOAD`, `TOOL_UNLOAD` as motion commands |
| `42-feature-pushraker` | `pushraker.py` | `get_notifications`, `set_notifications`, `test_notification` |
| `60-app-camera` | `camera.py` | refuses a snapshot of a camera that is off, with its setting |
| `61-app-remote-screen` | `touchscreen.py` | `get_touchscreen`, `tap_touchscreen` |

## Tests

```sh
python3 test/test_assistant.py
```

They need `deps/ai-assistant` checked out (`git submodule update --init`); the
daemon's own tests are in that repository.
