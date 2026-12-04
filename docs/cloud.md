---
title: Cloud Remote Access (Experimental)
---

# Cloud Remote Access (Experimental)


Control your printer remotely using cloud-based remote access providers.

> **Note**: Cloud providers are downloaded on-demand when enabled by the user. See [third-party integration design](design/third_party.md) for details on how external components are managed.

> **Warning**: This feature is experimental. Cloud services consume additional CPU and memory resources which may affect print quality or reliability during active prints. It is recommended to monitor system performance closely.

## Supported Providers

- **none** - Cloud access disabled (default)
- **octoeverywhere** - Remote access via [OctoEverywhere.com](https://octoeverywhere.com)
- **konnect** - Connect this printer to [Prusa Connect](https://connect.prusa3d.com), or to a self-hosted Prusa Connect where it can be listed as a Snapmaker U1, via [Konnect](https://github.com/hanzov69/konnect)

## OctoEverywhere

- Access your printer remotely from anywhere
- AI print failure detection and notifications
- Webcam streaming and timelapse
- Requires no port forwarding or VPN configuration

### Using firmware-config Web UI (preferred)

Navigate to the [firmware-config](firmware_config.md) web interface, go to the Remote Access section, and select OctoEverywhere under Cloud Provider. This will automatically download and install the OctoEverywhere plugin and display the account linking instructions.

### Manual Setup (advanced)

**Step 1:** Download OctoEverywhere (requires internet connection):
```bash
ssh root@<printer-ip>
extended-pkg octoeverywhere download
```

**Step 2:** Edit `extended/extended2.cfg`, set the `cloud`:
```ini
[remote_access]
cloud: octoeverywhere
```

**Step 3:** Start the cloud service:
```bash
/etc/init.d/S99cloud restart
```

**Step 4:** Link your account by downloading `octoeverywhere.log` from Mainsail or Fluidd to find the account linking URL. Open the URL in your browser to link your printer to your OctoEverywhere.com account.

**Need help?** Visit [OctoEverywhere Support for Snapmaker U1](https://octoeverywhere.com/s/snapmaker-u1) for assistance.

## Konnect

[Konnect](https://github.com/hanzov69/konnect) connects the printer to Prusa
Connect: Prusa's cloud, or a Prusa Connect server you host yourself.

**On Prusa's cloud** ([connect.prusa3d.com](https://connect.prusa3d.com)) the
printer shows on the dashboard with telemetry for all four toolheads, job
state and remote start/pause/stop, and its file listing with thumbnails.
Prusa's cloud only knows Prusa's own printers, so the U1 advertises as one of
them: a Prusa XL, the toolchanger profile, which Konnect's onboarding page
pre-selects. Files uploaded from Connect's web page do not reach a printer
registered as an XL; send them from the slicer or Fluidd/Mainsail and they
appear in Connect's file list. The onboarding page also offers the Prusa Pro
HT90 type, which takes uploads from Connect but shows a single toolhead.

**On a self-hosted Prusa Connect** there are two ways, set by Konnect's
`backend`:

| | `backend: pcl` (default) | `backend: u1` |
|---|---|---|
| Server | Any Prusa Connect build | One built with the community [Snapmaker U1 driver](https://github.com/hanzov69/pcl-u1-driver) |
| How | Konnect presents the U1 the way a Prusa printer presents itself | Konnect pairs with the server's U1 driver and relays the printer's Moonraker to it |
| The printer is listed as | A Prusa-style printer named U1, generic icon | A Snapmaker U1, with its own picture and factory serial |
| Four toolheads, filament type and colour | yes | yes |
| Job state, start, pause, resume, stop, temperatures | yes | yes |
| File listing, upload from the server, start a print | yes | yes |
| File thumbnails, slicer details, time left | no | yes |
| Chamber temperature, fans, light, top cover | no | yes |
| Per-object cancel, load and unload filament, bed mesh | no | yes |
| Build volume | none | 270 x 270 x 270 mm |

### Using firmware-config Web UI (preferred)

Navigate to the [firmware-config](firmware_config.md) web interface, go to the Remote Access section, and select Konnect under Cloud Provider. This will automatically download and install Konnect and start the service.

Then open `http://<printer-ip>/konnect/` to register the printer (see Step 4
below).

### Manual Setup (advanced)

**Step 1:** Download Konnect (requires internet connection):
```bash
ssh root@<printer-ip>
extended-pkg konnect download
```

**Step 2:** Edit `extended/extended2.cfg`, set the `cloud`:
```ini
[remote_access]
cloud: konnect
```

**Step 3:** Start the cloud service:
```bash
/etc/init.d/S99cloud restart
```

**Step 4:** Open `http://<printer-ip>/konnect/`, walk through the onboarding
(printer type, identity, server), click **Get code** and approve the code on
the server's add-printer page. Registration state persists in Moonraker's
database; disabling the provider stops the service without unregistering.

### Self-hosted server

The server can be chosen in Konnect's onboarding page ("Custom server"), or
pinned in `extended/extended2.cfg`:

```ini
[konnect]
pcl_host: 192.168.1.50
pcl_port: 8080
# pcl_tls: true        # if the server is served over HTTPS
```

With only this, the printer registers as a Prusa-style printer named U1,
which works with any Prusa Connect build.

### Self-hosted server with the Snapmaker U1 driver

Prusa Connect compiles its printer drivers in, so this needs a server that was
built with the [Snapmaker U1 driver](https://github.com/hanzov69/pcl-u1-driver).
A ready-made image is published at
[prusa-connect-u1](https://github.com/hanzov69/prusa-connect-u1), and the
driver's documentation covers setting the server up.

**Step 1:** Point Konnect at the server and choose the `u1` backend:

```ini
[konnect]
pcl_host: 192.168.1.50
pcl_port: 8080
backend: u1
# pcl_connector: u1    # only if the server's connector has another name
```

**Step 2:** Restart Konnect:

```bash
/etc/init.d/S98konnect restart
```

**Step 3:** Open `http://<printer-ip>/konnect/`. The page shows the server and
an eight-character pairing code. On the server, open **Add a printer**, check
the code matches, and approve it. The printer appears as a Snapmaker U1 within
a few seconds.

The same page can change the server (type an address, or upload the
`prusa_printer_settings.ini` that the server's Add a printer page generates)
and has an **Unpair** button. Changing the server or unpairing shows a new
code to approve.

Notes:

- The pairing is stored in `/home/lava/printer_data/config/.konnect-u1.json`
  and is bound to the printer's serial. Konnect reconnects by itself after
  the printer or the server restarts.
- The printer opens the connection, so the server does not need to reach the
  printer, and this works across subnets.
- A printer that was registered with the default backend and is then paired
  with `backend: u1` is a second entry on the server. Remove the old one
  there.
- Removing the printer on the server ends the pairing; the Konnect page then
  shows a new code.
