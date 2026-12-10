---
title: Push Notifications
---

# Push Notifications

Print, progress, error and filament notifications with camera snapshots,
sent through ntfy, Pushover, Gotify, Telegram, Discord, email or a webhook.
Every notification's text and picture can be edited, and you can add your
own.

<img src="screenshots/pushraker-ntfy-error.png" width="330" alt="An error notification in the ntfy app, with the printer's own text and a camera snapshot">
<img src="screenshots/pushraker-ntfy-complete.png" width="330" alt="Print complete in the ntfy app, with the snapshot taken before the printer parks">

*Error and print complete notifications*

[pushraker](https://github.com/noon92/pushraker) is built into the
firmware, but nothing is sent until you set it up: open **Push
Notifications** from the Links list at the top of
[Firmware Config](firmware_config.md) (`http://<printer>/notifications/`).

<img src="screenshots/pushraker-editor.png" alt="The editor for Print started: title, contents, the values they can use, the image, and a preview">

*Notification template editor*

<img src="screenshots/pushraker-email.png" width="600" alt="Not enough filament by email, with the spools and the order the printer would use them">

*Not enough filament by email*

## pushraker Documentation

- [Setup](https://github.com/noon92/pushraker/blob/main/docs/guide.md#setup)
- [Choosing a service](https://github.com/noon92/pushraker/blob/main/docs/guide.md#choosing-a-service)
- [Editing notifications](https://github.com/noon92/pushraker/blob/main/docs/guide.md#templates)
- [Custom notifications](https://github.com/noon92/pushraker/blob/main/docs/guide.md#custom-notifications)
- [Troubleshooting](https://github.com/noon92/pushraker/blob/main/docs/guide.md#troubleshooting)
- [Full guide](https://github.com/noon92/pushraker/blob/main/docs/guide.md)

Questions and ideas: the
[pushraker channel](https://discord.com/channels/1086575708903571536/1561488591228510308)
on the Snapmaker Discord.
