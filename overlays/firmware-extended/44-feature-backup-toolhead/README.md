# 44-feature-backup-toolhead

Continues a print on another toolhead when a spool gets stuck or runs out.
User documentation: [`docs/backup_toolhead.md`](../../../docs/backup_toolhead.md)

## Layout

| Path | What |
| --- | --- |
| `root/usr/local/bin/backup-toolhead.py` | Service. Polls Moonraker and starts the switch |
| `root/usr/local/bin/backup-toolhead-picker.py` | The windows on the touchscreen, one process per window |
| `root/usr/local/share/backup-toolhead/texts.json` | Their texts, by language |
| `root/etc/init.d/S99backup-toolhead` | Starts the service when `[backup_toolhead] mode` is `auto` or `screen` |
| `root/usr/local/share/firmware-config/functions/23_settings_snapmaker_components_backup_toolhead.yaml` | The setting |
| `test/test_backup_toolhead.py` | Runs the service against a fake Moonraker: `python3 test/test_backup_toolhead.py` |

## How the switch works

No stock file is patched. The service uses `INNER_AUTO_REPLENISH_FILAMENT`, the
stock auto-refill. It picks the first toolhead with the same filament
description, and resumes on the old toolhead while that one still has filament.
So for the time of the switch the service:

1. gives the stopped toolhead the filament description of the chosen one, if the
   stock rules would not pick it
2. disables the filament sensor of the stopped toolhead, with `SAVE=0`
3. runs `INNER_AUTO_REPLENISH_FILAMENT`
4. enables the sensor and restores the description

What to restore is first written to
`/oem/printer_data/config/extended/.backup-toolhead.json`, so it is also
restored after a power cut.

When a spool runs out, the stock auto-refill gets 6 seconds to act first.

## The picker

Draws to `/dev/fb0` and grabs `/dev/input/event0`. The stock `gui` process gets
`SIGSTOP` while the question is open and `SIGCONT` afterwards. If `gui` is not
running, the picker does not open.

During a switch it shows the old and the new toolhead. The service ends it with
`SIGTERM` when the switch is done, a tap closes it earlier.

The language is `system.language` in the `gui_config.json` of the stock GUI, read
each time a window opens. `texts.json` has the 12 stock languages and Polish.
Anything else is shown in English. The fonts are the stock ones in
`/home/lava/resource/font`.
