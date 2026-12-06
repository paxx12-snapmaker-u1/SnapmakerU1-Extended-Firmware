# MQTT TLS certificates (`S49mqtt-broker`)

How the printer's MQTT broker certificates are created and maintained.

## Where it lives

- Stock init script: `/etc/init.d/S49mqtt-broker` (in the stock base image;
  patched by overlay `15-fix-mqtt-certs`).
- Generator/validator: `/home/lava/bin/ca_tool.py` (stock).
- Live certificates: `/oem/printer_data/certs/` — `mqtt_ca.crt/.key`,
  `mqtt_server.crt/.key`, `mqtt_cli0.crt/.key`.

## Behaviour

On every boot, `check_tls_certs()` validates the CA certificate, the
server certificate and the server key (`ca_tool.py validate`). If any of
them is missing or invalid, it regenerates all three certificates with
`ca_tool.py generate` (3650-day validity, `not_before` = the firmware
build date).

Two invariants (both enforced by the `15-fix-mqtt-certs` patch, Paxx
issue #864):

1. **The build date is parsed robustly.** The date is the first 8-digit
   run in the version string, preferring `/etc/BASE_VERSION` when present
   (on extended firmware that file holds the stock version string, so the
   date is the true base build date). If no 8-digit run exists, the
   fallback date `20250101` is used. The old `${FULL_VERSION#*_}` parse
   assumed the stock `<version>_<date>` format; extended firmware writes
   `2.0.0-paxx12-24`, which parsed as `2.0.0-pa` and made every
   `ca_tool.py generate` call fail.
2. **A failed generation never destroys the live certificates.**
   Certificates are generated into a temp dir inside the certs directory
   (same filesystem, so the final move is atomic) and the live files are
   only replaced once all three have generated successfully and all six
   expected files exist. On any failure the temp dir is removed, the old
   certificates are left untouched, and the failure is logged.

## What is NOT checked

Only the CA certificate, server certificate and server key trigger a
regeneration. The client certificate/key (`mqtt_cli0`) is generated as
part of the set but its absence alone does not trigger a regeneration —
that is stock behaviour, kept as-is.

## Recovery

If a printer is already in the bricked state (no certificates, mosquitto
never starts, Klipper halts every boot), updating to a build containing
this fix lets S49 regenerate the certificates on the next boot. This
path is reasoned, not tested on hardware.
