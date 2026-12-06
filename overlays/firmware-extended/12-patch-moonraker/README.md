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

## Compatibility notes

- Patches apply on top of each other in order; 02 touches only the
  two `relative_path` computations inside `parse_thumbnails` and does
  not overlap 01's hunks.
- The optional `mods/afc` overlay carries its own thumbnail rewrite
  (`02-metadata-thumbnail-fix.patch`), which replaces the whole
  `parse_thumbnails` function. It was written against the stock
  function, so enabling the AFC mod after this patch lands needs its
  thumbnail patch rebased onto the new base.
