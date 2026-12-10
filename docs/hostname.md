---
title: Printer Hostname
---

# Printer Hostname

The extended firmware uses the printer name as the printer's network hostname, and sends it to your router when the printer requests an IP address (DHCP). Most home routers then add the name to their local DNS, so you can reach the printer at an address like `http://workshop-u1.home.lan` instead of its IP address.

On the stock firmware, every printer sends `U1` whatever it's named.

## Renaming the Printer

Rename the printer on the touchscreen or in Fluidd. Within a few seconds the hostname updates, and the printer renews its network lease so the router learns the new name.

The printer name is turned into a valid hostname:

- letters are lowercased
- apostrophes are removed
- spaces and other characters become `-`
- the result is cut to 63 characters

| Printer name | Hostname |
|--------------|----------|
| `U1` (default) | `u1` |
| `Kim's U1 #2` | `kims-u1-2` |
| `Workshop U1` | `workshop-u1` |
| `打印机` | `u1` (nothing usable is left) |

## Custom Hostname

To use a hostname that doesn't depend on the printer name:

1. Open [Firmware Config](firmware_config.md).
2. Go to **Settings > Network > Hostname** and pick **Custom…**.
3. Enter a hostname of 1–63 letters, digits or hyphens.

![Hostname setting in Firmware Config](screenshots/hostname-setting.png)

![Entering a custom hostname](screenshots/hostname-custom.png)

To change a custom hostname, pick **Automatic**, then **Custom…** again. Pick **Automatic** to go back to the printer name.

The **Network** section at the top of Firmware Config shows the current hostname, with your router's DNS domain added if the router provides one. For example: `workshop-u1.home.lan`.

![Current hostname in the Network status section](screenshots/hostname-status.png)

If the name doesn't resolve, check your router's settings. Some routers don't register DHCP hostnames in DNS at all, or need it enabled (often called "DHCP hostname registration" or "Local DNS").
