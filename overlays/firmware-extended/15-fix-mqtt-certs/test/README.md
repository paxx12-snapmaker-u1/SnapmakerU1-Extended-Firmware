# MQTT certificate regeneration test (Paxx issue #864)

Runs the patched `S49mqtt-broker` with no printer, inside a user+mount
namespace (`unshare --user --map-root-user --mount`). The printer paths
(`/etc/FULLVERSION`, `/etc/BASE_VERSION`, `/oem/printer_data/certs`,
`/home/lava/bin/ca_tool.py`, `/home/lava/printer_data/mqtt`) are
bind-mounted onto a fake tree, and PATH shims stand in for `python`
(`ca_tool.py`), `chown`, `logger`, `mosquitto_passwd` and `sync`.

## Usage

```bash
./mqtt_certs_test.sh [path-to-patched-S49mqtt-broker]
```

Default S49 path is the extracted stock rootfs copy
(`tmp/extracted-2.1.2/rootfs/etc/init.d/S49mqtt-broker`); run
`make extract` first. Exits 0 only if every scenario passes.

## Scenarios

| # | Name | Setup | Expected |
|---|------|-------|----------|
| 1 | stock-no-certs | stock version, no certs | date `20261110`, all 6 cert files created, no temp dir left |
| 2 | extended-with-base | extended version + `BASE_VERSION` | date `20261110` (`BASE_VERSION` preferred) |
| 3 | extended-no-base | extended version, no `BASE_VERSION` | date `20250101` (fallback) |
| 4 | empty-version | empty `FULLVERSION` | date `20250101` (fallback) |
| 5 | fail-preserves | invalid certs, generation fails | old certs byte-identical, failure logged, no temp dir left |
| 6 | valid-no-regen | certs already valid | no `generate` call at all, certs untouched |
| 7 | success-replaces | invalid certs, generation succeeds | new certs, stale temp dir cleaned, no temp dir left |

## Notes

- The harness creates the mount points (`/oem`, `/home/lava`,
  `/etc/FULLVERSION`, `/etc/BASE_VERSION`) on the host and removes them
  again on exit (trap). It refuses to run if any of them already exists.
- The script under test is the real patched file, executed with `sh`
  (dash here; BusyBox ash on the printer — both POSIX `sh`).
- No live printer test: this does not flash anything, start mosquitto,
  or boot a printer. The recovery path (update to a build with this fix
  and let S49 regenerate the certs on the next boot) is reasoned, not
  tested.
