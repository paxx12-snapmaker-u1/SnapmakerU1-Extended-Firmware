#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Compares the keys of two JSON files, a source and its translation. Prints
# each key that only one of them has and exits 1 if there is any.
#
# Usage: compare_keys.py <source.json> <translated.json>
import json, sys


def keys(o, prefix=""):
    """All key paths of a JSON object, nested keys joined with a dot."""
    out = set()
    if isinstance(o, dict):
        for k, v in o.items():
            out.add(prefix + k)
            out |= keys(v, f"{prefix}{k}.")
    return out


source, translated = (keys(json.load(open(p, encoding="utf-8"))) for p in sys.argv[1:3])
for k in sorted(source - translated):
    print(f"   {sys.argv[2]}: {k} missing")
for k in sorted(translated - source):
    print(f"   {sys.argv[2]}: {k} not in {sys.argv[1]}")
sys.exit(source != translated)
