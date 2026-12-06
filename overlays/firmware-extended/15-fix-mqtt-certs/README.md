# 15-fix-mqtt-certs

Fixes [Paxx issue #864](https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware/issues/864):
on extended firmware, `S49mqtt-broker` cannot regenerate missing MQTT TLS
certificates, so mosquitto never starts and Klipper halts on every boot.

## The bug

`S49mqtt-broker` derives `BUILD_DATE` from `/etc/FULLVERSION` by stripping
everything up to the first `_` and taking 8 characters. That assumes the
stock format `<version>_<YYYYMMDD...>`, but extended firmware writes
`2.0.0-paxx12-24` there, so the "date" comes out as `2.0.0-pa` and
`ca_tool.py generate` fails for the CA, server and client certificates.

Worse, `check_tls_certs()` deleted the old certificates
(`rm -rf $CERTS_DIR/mqtt_*`) *before* generating the new ones. Once
generation failed, the good certificates were already gone, so every
following boot failed the same way — and neither recovery file fixes it.
A printer in this state cannot recover without SSH.

## What the patch does

`patches/01-fix-mqtt-cert-regen.patch` (against stock 2.1.2.159
`etc/init.d/S49mqtt-broker`):

- **Parses the build date robustly.** It prefers `/etc/BASE_VERSION` when
  present (on extended firmware that file holds the stock version string —
  `01-store-version` moves `FULLVERSION` there at build time — so the
  certificate date is the true base build date). Otherwise it takes the
  first 8-digit run from the version string (`grep -oE '[0-9]{8}'`), with a
  fallback date (`20250101`) when there is none. On stock firmware this
  produces exactly the same date as before; on extended firmware it falls
  back to a valid date instead of `2.0.0-pa`.
- **Generates into a temp dir; replaces only on success.** The new
  certificates are generated into a temporary directory inside the certs
  directory (same filesystem, so the final move is an atomic rename) and
  the live certificates are only replaced once all three have generated
  successfully and all six expected files exist. If generation fails, the
  old certificates are left untouched, the temp dir is cleaned up, and the
  failure is logged. Stale temp dirs from a crashed earlier run are
  cleaned up at the start (only the `.mqtt-tmp.*` prefix, never live
  certificates).

Deliberately unchanged: which certificates trigger a regeneration (CA cert,
server cert, server key), the three `ca_tool.py generate` invocations and
their arguments, the 3650-day validity, and the `chown -R lava:lava` calls.

Out of scope (issue suggestion 3): making `full-recover.txt` /
`extended-recover.txt` verify MQTT certificates exist. That lives in
Paxx's own recovery code (`02-firmware-config` / `S49extended-config`
troubleshooting) and is a separate change.

## Verification

See [docs/design/mqtt_certs.md](../../../docs/design/mqtt_certs.md) for the
invariants, and `test/mqtt_certs_test.sh` for the harness (run it with no
printer: `./test/mqtt_certs_test.sh` after `make extract`). It checks the
date parsing against stock and extended version strings, confirms a failed
generation leaves existing certificates byte-identical, and confirms a
successful generation replaces them and cleans up the temp dir.

**Not verified:** no live printer test was possible. This was not flashed
to a printer, mosquitto was not started on real hardware, and the recovery
path (updating to a build with this fix and letting S49 regenerate the
certs on the next boot) is reasoned, not tested.
