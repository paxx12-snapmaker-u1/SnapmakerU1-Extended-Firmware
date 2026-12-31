---
title: Backup Toolhead
---

# Backup Toolhead

Continues a print on another toolhead when a spool gets stuck or runs out.

The stock firmware switches by itself only when a spool runs out, and only to a
matching filament. When a spool gets tangled, it pauses and waits. This feature
covers the tangled spool too, and lets you pick a backup of another colour or
brand.

It is disabled by default.

## Setup

1. On the touchscreen, turn on **Auto-Refill** and **Air Printing Detection**
2. Load a backup spool and set its filament on the touchscreen
3. In Firmware Config, open **Snapmaker Components → Backup Toolhead** and select
   a mode

![Backup Toolhead in the Firmware Config settings](images/backup_toolhead_setting.png)

| Mode | What it does |
|---|---|
| Disabled | Stock behaviour |
| Automatic | Switches to a toolhead with the same brand, type and subtype. The same colour is preferred. Another colour is used only if the stock auto-refill setting allows it |
| Touchscreen | As above, and asks on the touchscreen for a backup when there is no identical spool |

## Choosing on the touchscreen

The number in a circle is the toolhead number, and the colour is the filament
loaded in it. The text is in the language selected on the touchscreen.

![Two toolheads are printing, a backup is selected for each](images/backup_toolhead_start.png)

- **When a print starts**, each row shows a toolhead that prints and the ones that
  can take over from it. If one is already marked, it is the one that takes over
  without a tap: the stock auto-refill would pick it. Tap to confirm it or to
  choose another. The print does not wait for the answer, and the
  question closes after a minute. It is not asked for a toolhead that has an
  identical spool loaded as its backup
- **When you pause a print**, the other toolheads are offered for 20 seconds. Tap
  one to continue with it, or wait to keep the print paused. The new toolhead
  also takes over the backup you picked at the start

  ![The print is paused, white in toolhead 2 is selected](images/backup_toolhead_pause.png)

- **When a spool stops and no backup is known**, the print is paused and the
  question stays open for 10 minutes
- **During a switch**, the screen shows which toolhead takes over. Tap to close it

  ![Toolhead 2 stopped, switching to toolhead 4](images/backup_toolhead_switch.png)

The backup needs the same filament type (for example PLA and PLA) and the same
nozzle. The choice applies to the current print only.

The stock touchscreen interface is stopped while the question is shown and
continues afterwards. Its files are not changed. The question is not available
with [HelixScreen](helixscreen.md); there the feature works as in automatic mode.

## Good to know

> The toolheads start moving on their own after the pause. Keep your hands out
> of the printer.

- A tangled spool can leave a mark on the print. The printer notices it after
  about 6 mm of filament, so the last lines before the switch can be thin or have
  a gap
- A toolhead that stopped is not used again as a backup in the same print
- The tangle message can stay on the touchscreen while the print goes on

## Checking that it works

The log is in `/tmp/backup-toolhead.log`. Over SSH, this treats the printing
toolhead as tangled without touching a spool:

```bash
/etc/init.d/S99backup-toolhead test
```

The printer pauses, switches to the backup and continues.
