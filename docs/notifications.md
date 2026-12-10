---
title: Push Notifications
---

# Push Notifications

Print, progress, error and filament notifications with camera snapshots,
sent to your phone or inbox.

[pushraker](https://github.com/noon92/pushraker) is built into the
firmware. Nothing is sent until you set it up.

<img src="screenshots/pushraker-ntfy-error.png" width="330" alt="An error notification in the ntfy app, with the printer's own text and a camera snapshot">

## What It Provides

- **Print:** started, paused, resumed, complete, cancelled,
  progress, first layer, status reports.
- **Printer:** errors with the printer's own text, Klipper shutdown,
  power-loss recovery, touchscreen calibrations.
- **Chamber, filament and toolheads:** chamber and driver temperature,
  filament loaded, spools running low or short ([Spoolman](spoolman.md)),
  backup spools, empty MMU slots.
- **Pictures:** a camera snapshot (taken before the printer parks at the
  end of a print), the model preview, or a picture of the spools.
- **Sent to:** ntfy, Pushover, Gotify, Telegram, Discord, email, or a
  webhook.
- **Editable:** every notification's title, text and picture, with a live
  preview. You can add your own, sent on a condition you set or from a
  macro.

## Setting It Up

1. Open [Firmware Config](firmware_config.md) and click **Push
   Notifications** in the Links list at the top
   (`http://<printer>/notifications/`).
2. Check **Enable notifications**.
3. Pick a **Push service**. The quickest is **ntfy**: install the
   [ntfy app](https://docs.ntfy.sh/subscribe/phone/), click **Use public
   server** and **Random**, then subscribe to that topic in the app.
   (Anyone who knows the topic can read the public server's notifications;
   for everyday use, a self-hosted server is better.)
4. For email, check **Send email notifications** and fill in your
   provider's details.
5. Tick **Push** and/or **Email** for each notification you want.
6. Click **Send Test**, then **Save & Apply**. Changes apply at once, even
   mid-print: nothing restarts.

## Editing Notifications

Click **Edit** next to a notification to change its title, text, picture
and priority. The preview shows the result with your printer's values.

![The notification editor: title, contents, values, image and a preview](screenshots/pushraker-editor.png)

## More

- [pushraker guide](https://github.com/noon92/pushraker/blob/main/docs/guide.md):
  every service step by step, self-hosting ntfy, templates, custom
  notifications, notifications from G-code, backup, troubleshooting.
- Settings live in `printer_data/config/pushraker.conf`; tokens and
  passwords in `printer_data/pushraker.secrets`, never in backups.
- Each firmware release includes the pushraker version it was built with.
- Questions and ideas: the
  [pushraker channel](https://discord.com/channels/1086575708903571536/1561488591228510308)
  on the Snapmaker Discord.
