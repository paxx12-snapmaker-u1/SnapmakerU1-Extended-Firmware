#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Compares two JSON files, a source and its translation: both must have the
# same keys at every level, each value the same type, and each text the same number of `#`
# and `%` characters, which the GUI fills in. Prints every difference and
# exits 1 if there is any.
#
# Usage: compare_keys.py <source.json> <translated.json>
import json, sys


def compare(a, b, path="(top)"):
    """Differences between a source value and its translation, nested
    objects and lists included. `path` names the value, like `_meta.version`."""
    at = lambda k: k if path == "(top)" else f"{path}.{k}"
    if type(a) is not type(b):
        return [f"{path} is {type(b).__name__}, expected {type(a).__name__}"]
    if isinstance(a, dict):
        errors = [f"{at(k)} missing" for k in a.keys() - b.keys()]
        errors += [f"{at(k)} not in source" for k in b.keys() - a.keys()]
        for k in a.keys() & b.keys():
            errors += compare(a[k], b[k], at(k))
        return errors
    if isinstance(a, list):
        if len(a) != len(b):
            return [f"{path} has {len(b)} items, expected {len(a)}"]
        return [e for i, (x, y) in enumerate(zip(a, b)) for e in compare(x, y, at(i))]
    if isinstance(a, str):
        return [f"{path} has {b.count(c)} '{c}', expected {a.count(c)}" for c in "#%" if a.count(c) != b.count(c)]
    return []


source, translated = (json.load(open(p, encoding="utf-8")) for p in sys.argv[1:3])
errors = sorted(compare(source, translated))
for e in errors:
    print(f"   {sys.argv[2]}: {e}")
sys.exit(bool(errors))
