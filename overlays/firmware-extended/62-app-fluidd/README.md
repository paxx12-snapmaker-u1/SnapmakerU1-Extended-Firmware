# 62-app-fluidd

Installs Fluidd (pinned release zip, see `pre-scripts/01-install-fluidd.sh`)
and patches the built bundle. Fluidd ships as a prebuilt zip, so patches here
target the built files under `home/lava/fluidd/`, not Fluidd source. They are
applied by `scripts/create_firmware.sh` with
`patch -F 0 --no-backup-if-mismatch -p1` after the pre-script extracts the zip.

## Pinned versions

- Fluidd `v1.38.1` (latest upstream release; no newer release exists yet).
- The Mainsail half of issues #629 / #650 is already covered: Mainsail is
  pinned at `v2.19.0` in `63-app-mainsail`, which contains upstream
  [mainsail PR #2617](https://github.com/mainsail-crew/mainsail/pull/2617)
  (fixes the null-`gcode_macro m600` crash in `getMacros` that hid the
  Heightmap entry and Macros). No Mainsail change is needed here.

## Patch set in `patches/`

- `03-enable-fluidd-pointer-events-for-screen.patch`
  - Appends a `<style>` block to `index.html` re-enabling pointer events on
    the screen/filament camera iframes.
- `04-fix-fluidd-bedmesh-flag.patch`
  - Fixes #629 / #650 (Fluidd side): the Bed Mesh dashboard card and the
    Tune-page Bed Mesh controls are hidden even though Moonraker exposes a
    valid `bed_mesh` object and a completed mesh
    (`/printer/objects/query?bed_mesh`).
  - Root cause: Fluidd's `mesh/getSupportsBedMesh` getter only checks
    `configfile.settings.bed_mesh != null`. Klipper builds
    `configfile.settings` solely from config options actually read during
    config validation, and on this firmware that key can be absent (or the
    configfile can lag behind the printer objects at (re)subscribe time)
    while the live `bed_mesh` object is present — so the flag evaluates
    false and both views hide the mesh. Fluidd's neighbouring getters
    (`getBedMeshProfiles`, `getCurrentMeshData`) already read the mesh from
    the live `printer.bed_mesh` object.
  - The patch changes the single minified getter in
    `assets/index-B5NJjjpu.js` from
    `getSupportsBedMesh:(e,t,n,r)=>r[`printer/getPrinterSettings`].bed_mesh!=null`
    to
    `getSupportsBedMesh:(e,t,n,r)=>r[`printer/getPrinterSettings`].bed_mesh!=null||n.printer.printer.bed_mesh!=null`
    (here `n` is the Vuex root state, the same `rootState.printer.printer.bed_mesh`
    the neighbouring getters use). Display-only: it only un-hides the card
    and controls when a live `bed_mesh` object exists; it does not touch
    Klipper, Moonraker, or the mesh itself.

## Re-generating the Fluidd patch on a version bump

`04-fix-fluidd-bedmesh-flag.patch` is tied to the pinned Fluidd release:
the chunk filename (`index-B5NJjjpu.js`) is content-hashed and the patched
line is minified, so a Fluidd bump **will** break the patch. That is
intentional — `create_firmware.sh` runs `patch` under `set -e`, so a stale
patch fails the build loudly instead of silently shipping unpatched.

To re-generate after a bump:

1. Download the new pinned `fluidd.zip` and verify its SHA256 against
   `pre-scripts/01-install-fluidd.sh`.
2. Extract it, find the chunk containing `getSupportsBedMesh`, and confirm
   the getter still reads only `configfile.settings.bed_mesh`.
3. Replace that expression with the `|| rootState.printer.printer.bed_mesh
   != null` form and emit a `-U0` unified diff with the
   `rootfs.original/home/lava/fluidd/...` / `rootfs/home/lava/fluidd/...`
   labels (same layout as the existing patch).
4. Re-run the harness: apply all patches in `patches/` to a fresh extract
   with the repo's exact `patch -F 0` command, `node --check` the patched
   chunk, and exercise the getter with and without a live `bed_mesh`
   object (including the negative control: the unpatched bundle must still
   hide the mesh when `settings.bed_mesh` is absent).
