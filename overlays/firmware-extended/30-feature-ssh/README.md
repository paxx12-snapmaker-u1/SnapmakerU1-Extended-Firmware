# 30-feature-ssh

SSH access via dropbear, gated on the `remote_access.ssh` setting in
`extended2.cfg` and toggled from the firmware-config web UI
(`14_settings_ssh.yaml`).

## Scope

Patch set in `overlays/firmware-extended/30-feature-ssh/patches`:

- `01-check-ssh-config.patch`
  - Only starts dropbear when SSH is enabled in `extended2.cfg`
    (`remote_access.ssh`); otherwise `start()` returns immediately.
- `02-persist-ssh-host-key.patch`
  - Stores the ed25519 host key in `/home/lava/printer_data/dropbear/`
    and points dropbear at it with `-r`, so the key survives reboots
    and firmware updates (`printer_data` always persists). It must
    NOT live under `printer_data/config/`: Moonraker serves that
    directory to the web UI, so a private key there would be
    downloadable by anyone who can reach the UI. `printer_data/dropbear/`
    is not a served file root (same pattern as `printer_data/tailscale/`),
    the directory is mode 0700 and the key mode 0600. An earlier build
    of this patch used the config directory; the script deletes that
    legacy copy on start and never reuses it, since it must be treated
    as exposed.
  - The key is generated once with `dropbearkey` the first time it is
    missing. That step is required: dropbear's `-R` only generates the
    *default* key files (in `/etc/dropbear`, a symlink to tmpfs
    `/var/run/dropbear` on this printer), never a `-r` file — passing
    `-r` alone would still regenerate the key on every boot.
  - `-R` is kept: once the persistent key is loaded it is inert, and
    if the persistent key is ever unreadable SSH still comes up
    (with a fresh tmpfs key) instead of refusing to start.
  - Only ed25519 is persisted: it is the only host key dropbear on
    this printer actually creates and serves (clients negotiate
    ssh-ed25519; RSA/ECDSA/DSS keys are never generated in practice).
    A client that negotiated another type would still get a
    tmpfs-generated key for that type, as today.

## First boot after the update

The key is generated on the first boot with this patch, so SSH clients
see exactly one more host-key change, then the fingerprint stays
stable across every later reboot and update.

## Tests

`test/ssh_host_key_persistence_test.py` (stdlib only) applies the
patches to a stock S50dropbear with the same flags
`create_firmware.sh` uses, then boots the resulting script twice in a
bwrap sandbox (tmpfs `/etc/dropbear`, persistent printer data) with a
stub dropbear modelling dropbear 2022.83's host-key rules, and checks
the served fingerprint is identical across boots. A negative control
drives the patch-01-only script and checks the served key changes.

    python3 overlays/firmware-extended/30-feature-ssh/test/ssh_host_key_persistence_test.py [--stock PATH]

The stock S50dropbear comes from `make extract`
(`tmp/extracted-2.1.2/rootfs.original/etc/init.d/S50dropbear`), or pass
`--stock`. The bwrap part is skipped with a clear message when bwrap
is not available.
