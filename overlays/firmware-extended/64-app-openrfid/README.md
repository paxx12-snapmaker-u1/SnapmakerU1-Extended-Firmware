# 64-app-openrfid

This overlay installs [OpenRFID](https://github.com/suchmememanyskill/OpenRFID)
and patches the installed tree.

## Install

`pre-scripts/01-install-openrfid.sh` clones OpenRFID at the pinned SHA
(`GIT_SHA=302f63e32b30c41dc47792b5351650d88bb48c2a`) and runs
`make install DESTDIR="$ROOTFS_DIR/usr/local/share/openrfid"`.

## Patches

Patches in `patches/` are applied by `create_firmware.sh` after the
pre-scripts run, so they patch the installed tree under
`$ROOTFS_DIR/usr/local/share/openrfid` (paths in the patch files are
relative to that root). Patch application uses `patch -F 0`, so a stale
hunk fails the build loudly instead of applying with fuzz.

Patches are written against the pinned SHA above. If the pin moves,
re-verify each patch applies cleanly against the new tree before bumping.

- `01-snapmaker-subtype-codes-9-18-and-unknown-subtype-fallback.patch`
  - `tag/snapmaker/constants.py`: adds subtype codes 9-18 (`90A`, `85A`,
    `Wood`, `Translucent`, `Full Spectrum`, `Glow`, `Rainbow`, `Marble`,
    `Starlight`, `Aero`), matching stock Klipper's
    `filament_protocol.py` table. Without them, current Snapmaker spools
    (PLA Full Spectrum, PLA WOOD, PETG Translucent) were rejected with
    `Unknown sub type code` (#948, #835).
  - `tag/snapmaker/processor.py`: an unknown subtype code no longer
    rejects the whole tag. The tag decodes with its real type, colours,
    temperatures and SKU, and the subtype falls back to `Basic`.

These changes belong upstream in OpenRFID; this patch is the Paxx-side
stopgap until upstream takes them and the pin can be bumped. Test:
`test/snapmaker_subtype_test.py <openrfid-tree-root>` (offline, stubs the
RSA signature check).

## Stability

- This is internal and may change without backward-compatibility guarantees.
