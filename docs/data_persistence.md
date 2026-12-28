---
title: Data Persistence
---

# Data Persistence

By default, Snapmaker firmware resets all system changes on reboot for stability.

## Enable System Persistence

To persist system-level changes to `/etc` (SSH passwords, authorized keys, etc.):

```bash
touch /oem/.debug
```

To restore pristine system state:

```bash
rm /oem/.debug
reboot
```

## Printer Data

The `/home/lava/printer_data` directory always persists, regardless of `/oem/.debug`.

SSH authorized keys and the ed25519 host key are stored in `/oem/printer_data/dropbear/`, so they persist across reboots and firmware upgrades. See [SSH Access](ssh_access.md#authorized-keys).

## Firmware Upgrades

**Firmware upgrades automatically remove all persisted changes and delete `/oem/.debug`.**

After upgrading, you can re-enable persistence if needed:

```bash
touch /oem/.debug
```
