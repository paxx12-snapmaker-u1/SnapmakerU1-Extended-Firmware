# 12-patch-moonraker

Patches to the stock Moonraker in `home/lava/moonraker`. Applied in
filename order by `scripts/create_firmware.sh`
(`patch -F 0 --no-backup-if-mismatch -p1`).

## Patch set

- `01-metadata-filament-weights-colors.patch`
  - Adds `filament_weights` / `filament_colors` metadata parsing for
    G-code files (weights from `filament used [g]`, colours from
    `filament_colour`).
- `02-metadata-thumbnail-subdir-path.patch` (#941)
  - Fixes the thumbnail `relative_path` reported for G-code files in
    subdirectories of the `gcodes` root. Stock Moonraker writes the
    thumbnail under the root `.thumbs` dir
    (`gcodes/.thumbs/<subdir>/<name>-300x300.png`) but reported the
    path as `.thumbs/<subdir>/<name>`, which Fluidd/Mainsail resolve
    against the G-code file's own directory — doubling the subdir
    (`gcodes/tools/.thumbs/tools/...`, a 404). The patch reports the
    path relative to the G-code file's directory instead
    (`../.thumbs/tools/<name>` for `gcodes/tools/<file>`), which
    resolves to the file on disk. Root-level files are unchanged
    (`.thumbs/<name>`). The same correction is applied to the
    synthesized 96x96 thumbnail. Where the thumbnails are written
    does not change, so the printer's own screens keep working.
  - Test: `test/test_metadata_thumbnails_941.py` drives the real
    `parse_thumbnails` (root file, one-level subdir, nested subdir,
    file with no thumbnails) and, with `--expect-buggy`, proves the
    harness catches the bug on unpatched code.
- `03-metadata-thumbnail-subdir-path-cura.patch` (sibling of #941)
  - The same doubled-subdir flaw, in a different function:
    `Cura.parse_thumbnails` — the fallback that reports thumbnails
    extracted from UFP files (Cura's package format). Stock reported
    `rel_path_full` / `rel_path_medium` as
    `.thumbs/<subdir>/<name>.png`, while the thumbnail file itself
    lives under the root `.thumbs` dir
    (`gcodes/.thumbs/<subdir>/<name>.png`); Fluidd/Mainsail resolve
    the reported path against the G-code file's own directory and
    double the subdir, exactly as in #941. The patch reports both
    paths relative to the G-code file's directory instead
    (`../.thumbs/tools/<name>` for `gcodes/tools/<file>`). Root-level
    files are unchanged (`.thumbs/<name>`). Note: this is
    `Cura.parse_thumbnails`, not `Slic3rPE`'s — Slic3rPE's own
    `parse_thumbnails` just returns `None`; the flawed function is
    the UFP fallback in the `Cura` class.
  - Test: `test/test_metadata_thumbnails_941_slic3rpe.py` drives the
    real `Cura.parse_thumbnails` (root file, one-level subdir,
    nested subdir, file with no thumbnail on disk) and, with
    `--expect-buggy`, proves the harness catches the bug on
    unpatched code.

## Compatibility notes

- Patches apply on top of each other in order; 02 touches only the
  two `relative_path` computations inside the base `parse_thumbnails`
  and 03 touches only the two inside `Cura.parse_thumbnails` — neither
  overlaps 01's hunks or each other.
- The optional `mods/afc` overlay carries its own thumbnail rewrite
  (`02-metadata-thumbnail-fix.patch`), which replaces the whole base
  `parse_thumbnails` function. It was written against the stock
  function, so enabling the AFC mod after patch 02 lands needs its
  thumbnail patch rebased onto the new base. Patch 03 is unaffected:
  the AFC rewrite does not touch `Cura.parse_thumbnails`.
- Both thumbnail fixes rely on standard URL dot-segment
  normalisation: the reported path for subdir files contains `..`,
  and the browser (for Fluidd/Mainsail) or the HTTP client
  (Home Assistant uses aiohttp, which normalises the same way)
  resolves it to the real file. A client that fetched the raw
  string without normalising would still request the doubled path.
  Note also that Moonraker's own `/server/files/thumbnails`
  endpoint (`_handle_list_thumbs` in `file_manager.py`) strips the
  first `/`-separated segment of `relative_path` before joining it
  under `.thumbs`, so it does not resolve `..`-prefixed paths the
  way Fluidd does — that endpoint predates both fixes and is out of
  scope for this patch series.
