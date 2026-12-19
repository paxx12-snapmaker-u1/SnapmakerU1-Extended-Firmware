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
3. Restart the printer
4. The printer sets `ssh: true` in `extended2.cfg`, deletes the file and starts SSH
   on the same boot
5. Remove the USB drive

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
