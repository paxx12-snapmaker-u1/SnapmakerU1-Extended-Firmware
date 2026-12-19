---
title: SSH Access
---

# SSH Access

Starting with v1.2.0, SSH access is supported natively via the printer GUI.

Navigate to `Settings` > `Maintenance` > `Root Access` > Agree (scroll down to accept) > `Open`.

Toggle SSH from the printer's web interface:

1. Open `http://<printer-ip>/firmware-config/` in a browser.
2. Scroll down to the SSH access section and enable it.

## Enable SSH from a USB drive

Use this when neither the touchscreen nor Firmware Config can be reached, for
example when the printer is stuck in onboarding after `extended-recover.txt` or
`full-recover.txt` reset SSH to off. It changes nothing else.

1. Create an empty file named `enable-ssh.txt` on a FAT32 USB drive
   (`enable-ssh.txt.txt` is also recognised)
2. Insert the USB drive into the printer
3. Turn the printer off and on again
4. The printer sets `ssh: true` in `extended2.cfg`, deletes the file, starts SSH,
   checks that it answers, writes `enable-ssh-log.txt` to the drive and unmounts
   the drive
5. Wait 2 minutes after turning the printer on, then remove the USB drive and read
   `enable-ssh-log.txt` on a computer

The same log is kept on the printer in `printer_data/logs/enable-ssh.log`. Every
line has a UTC timestamp, and the log starts with the time since boot. It records:

- whether `ssh: true` was saved
- whether a `dropbear` process is running and port 22 is listening
- the reply to a connection to port 22 on `127.0.0.1`. A working server answers
  with a line that starts with `SSH-`
- the printer's IP addresses
- a `RESULT` line, and a `FAIL` line for each check that failed

If Wi-Fi was never set up on the printer, or was reset, the printer has no IP
address and can't be reached over SSH. Connect it with an Ethernet cable.

If the log says SSH is on but your computer can't connect, the problem is between
the two, for example a different network, VLAN, guest Wi-Fi or a firewall.

To run full recovery and keep SSH on afterwards, put both `full-recover.txt` and
`enable-ssh.txt` on the drive. Full recovery runs and reboots first, then SSH is
turned on during the next boot.

## Credentials

- User: `root` / Password: `snapmaker`
- User: `lava` / Password: `snapmaker`

## Connecting

```bash
ssh root@<printer-ip>
```

Replace `<printer-ip>` with your printer's IP address.

## Changing Passwords

To persist password changes across reboots, enable data persistence. See [Data Persistence](data_persistence.md).

## Security Considerations

- SSH provides full system access to your printer
- Only enable SSH on trusted networks
- Consider disabling SSH when not actively needed
- Change default credentials after first login
