#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Compares two JSON files, a source and its translation: both must have the
# same keys, each value the same type, and each text the same number of `#`
# and `%` characters, which the GUI fills in. Prints every difference and
# exits 1 if there is any.
#
# Usage: compare_keys.py <source.json> <translated.json>
import json, sys


def flatten(o, prefix=""):
    """Map of key path to value, nested keys joined with a dot."""
    out = {}
    for k, v in o.items():
        out[prefix + k] = v
        if isinstance(v, dict):
            out |= flatten(v, f"{prefix}{k}.")
    return out


source, translated = (flatten(json.load(open(p, encoding="utf-8"))) for p in sys.argv[1:3])
name = sys.argv[2]
errors = [f"{k} missing" for k in sorted(source.keys() - translated.keys())]
errors += [f"{k} not in {sys.argv[1]}" for k in sorted(translated.keys() - source.keys())]
for k in sorted(source.keys() & translated.keys()):
    a, b = source[k], translated[k]
    if type(a) is not type(b):
        errors.append(f"{k} is {type(b).__name__}, expected {type(a).__name__}")
    elif isinstance(a, str):
        for c in "#%":
            if a.count(c) != b.count(c):
                errors.append(f"{k} has {b.count(c)} '{c}', expected {a.count(c)}")
for e in errors:
    print(f"   {name}: {e}")
sys.exit(bool(errors))
