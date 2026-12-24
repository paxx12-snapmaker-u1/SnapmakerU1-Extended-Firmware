---
title: Syncthing File Synchronization (Experimental)
---

# Syncthing File Synchronization (Experimental)

[Syncthing](https://syncthing.net) synchronizes folders between the printer and
your other devices, without a central server.

> **Note**: Syncthing is downloaded on-demand when enabled by the user. See [third-party integration design](design/third_party.md) for details on how external components are managed.

> **Warning**: This feature is experimental. Scanning and transferring files uses CPU, memory and storage bandwidth, which may affect print quality or reliability during active prints.

> **Warning**: Syncthing starts without a password. [Set a GUI user and password](#set-a-user-and-password) right after enabling it. This is required for a secure setup.

## Installation

### Using firmware-config Web UI (preferred)

Navigate to the [firmware-config](firmware_config.md) web interface, go to the Integrations section, and enable Syncthing. This downloads Syncthing and starts it.

### Manual setup (advanced)

Requires [SSH access](ssh_access.md) and an internet connection.

```bash
ssh root@<printer-ip>
extended-pkg syncthing download
```

Edit `extended/extended2.cfg`:

```ini
[components]
syncthing: true
```

Start the service:

```bash
/etc/init.d/S99syncthing restart
```

## Configuration

### Set a user and password

Syncthing's own login is the only protection of its web UI. [Web Authentication](firmware_config.md) does not cover `/syncthing/`.

Until a user and password are set, anyone who can reach the printer, over your network or a VPN, can open `/syncthing/`. They can add their own device and read or change any file the `lava` user can access, including the printer configuration.

1. Open `http://<printer-ip>/syncthing/`
2. Go to Actions, Settings, GUI
3. Fill in GUI Authentication User and GUI Authentication Password, then save
4. Check that the page now asks you to log in

Use a password you do not use elsewhere. Over `http://` it is sent unencrypted, so do not expose the printer to the internet.

### Network

Global discovery, relaying, NAT traversal and crash reporting are enabled by Syncthing's defaults. Change them in the Syncthing settings if you only want to sync on your local network.

## Usage

1. Add your other device under Add Remote Device, using its device ID. The printer's device ID is shown in firmware-config and under Actions, Show ID
2. Accept the printer on the other device
3. Add a folder and share it with that device

### Folder locations

A path starting with `~` is inside `/oem/printer_data/syncthing/`, for example `~/Sync`.

Folders outside it can be added by their full path:

| Content | Path |
| --- | --- |
| G-code files | `/userdata/gcodes` |
| Printer configuration | `/oem/printer_data/config` |

A device that shares the configuration folder can change how the printer behaves.

### Share G-code between several U1 printers

With a shared G-code folder, a file uploaded to one U1 can be printed on any of them.

Enable Syncthing on every printer and [set a user and password](#set-a-user-and-password) on each. Give each printer its own name under Actions, Settings, General, Device Name, so you can tell them apart.

1. Pick one printer as the first. Pair each other printer with it: add them to each other under Add Remote Device
2. On the first printer, add a folder with the path `/userdata/gcodes` and share it with the other printers
3. On each other printer, accept the folder and set Folder Path to `/userdata/gcodes`
4. On every printer, edit the folder and enter these lines under Ignore Patterns:

```text
.udisk
(?d).thumbs
```

`.udisk` is the link to the USB drive. `.thumbs` holds thumbnails, which each printer creates for itself. Ignore patterns are not synced, so each printer needs its own copy.

By default, changes go in all directions:

- Deleting, renaming or overwriting a file on one printer does the same on the others
- Files already on the printers are combined. If two differ but have the same name, one is renamed to include `sync-conflict`
- Each printer needs enough free space for all the files
- A printer that was off catches up once it is on and can reach a printer that has the changes

#### One-way distribution

To manage the files in one place, such as a computer or one of the printers, set Folder Type (under Advanced in the folder settings) to Send Only there, and to Receive Only on the other printers. Changes made on a Receive Only printer are not sent to the others.

Transferring large files uses CPU and storage bandwidth. Pause the folder on a printer while it prints if print quality suffers.

## Data

Config, device keys, the index database, logs and `~` folders are in `/oem/printer_data/syncthing/`. This directory is kept across reboots and firmware upgrades.

Disabling Syncthing removes the program and keeps the data. To delete the data, including any folders stored inside it:

```bash
rm -rf /oem/printer_data/syncthing
```

## Upgrades

The version is pinned by the firmware, and Syncthing's own upgrade function is turned off.

If Syncthing is enabled, it is also downloaded at boot when it is missing or older than the pinned version, for example after a firmware update. This needs an internet connection:

- A missing install is downloaded in the background, then started
- An older install is started first, then upgraded and restarted
- A failed download is retried every 30 seconds, 20 times, and again at the next boot
- The output is in `/oem/printer_data/syncthing/download.log`

firmware-config also offers an Upgrade Syncthing action while the installed version is older.

## Limitations

- `/oem` is a 1 GiB partition shared with installed apps and printer data. Keep large folders off it
- Syncthing runs as the `lava` user and can only sync files that user can access
- It is limited to one CPU core, runs at a lower priority and has a memory limit of 192 MB. Large folders may scan slowly or not fit
- The GUI address is fixed to `127.0.0.1:8384`. Changing it in the Syncthing settings has no effect
- Incoming connections use port `22000` (TCP and UDP), and local discovery uses UDP port `21027`
