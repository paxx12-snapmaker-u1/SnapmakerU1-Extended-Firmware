#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Build-time check of the bundled touchscreen translations against the stock
# firmware in the build root. Not installed in the image. The glyph check
# follows the idea of the language checker in #931 by u1lab.
#
# Usage: validate_translations.py <rootfs> <gui-i18n dir> <lmd hook> <settings yaml>
import glob, json, os, re, struct, sys

ROOTFS, I18N, HOOK, YAML = sys.argv[1:5]
RES = os.path.join(ROOTFS, "home/lava/resource")
KINDS = (("locales/{}.json", "UI"), ("text/exception_{}.json", "error"))
# printf conversions, {name} fields, `#` (replaced by the GUI) and the `_` that splits error title and text
PLACEHOLDER = re.compile(r"%[-+# 0]*\d*(?:\.\d+)?[hlLqjzt]*[sdiuxXcfeEgGpo%]|\{[^{}]*\}|#|_")


def cmap(path):
    """Code points that a TrueType font has glyphs for (cmap formats 4 and 12)."""
    b = open(path, "rb").read()
    tables = {b[12 + 16 * i:16 + 16 * i]: struct.unpack_from(">I", b, 20 + 16 * i)[0]
              for i in range(struct.unpack_from(">H", b, 4)[0])}
    off, chars = tables[b"cmap"], set()
    for i in range(struct.unpack_from(">H", b, off + 2)[0]):
        pid, eid, sub = struct.unpack_from(">HHI", b, off + 4 + 8 * i)
        s = off + sub
        fmt = struct.unpack_from(">H", b, s)[0]
        if not (pid == 0 or (pid == 3 and eid in (1, 10))):
            continue
        if fmt == 4:
            n = struct.unpack_from(">H", b, s + 6)[0] // 2
            ends, starts = s + 14, s + 16 + 2 * n
            deltas, ranges = starts + 2 * n, starts + 4 * n
            for k in range(n):
                end, start = (struct.unpack_from(">H", b, p + 2 * k)[0] for p in (ends, starts))
                delta, rng = (struct.unpack_from(">H", b, p + 2 * k)[0] for p in (deltas, ranges))
                for c in range(start, end + 1):
                    if c == 0xFFFF:
                        continue
                    g = (c + delta) & 0xFFFF if rng == 0 else struct.unpack_from(">H", b, ranges + 2 * k + rng + 2 * (c - start))[0]
                    if g:
                        chars.add(c)
        elif fmt == 12:
            for k in range(struct.unpack_from(">I", b, s + 12)[0]):
                start, end, _ = struct.unpack_from(">III", b, s + 16 + 12 * k)
                chars.update(range(start, end + 1))
    return chars


def load(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def compare(ref, tr, path, font, errors):
    """Append a message to `errors` for every difference between stock `ref` and translation `tr`."""
    if type(ref) is not type(tr):
        errors.append(f"{path[:-1] or '(file)'}: expected {type(ref).__name__}, found {type(tr).__name__}")
    elif isinstance(ref, dict):
        errors += [f"{path}{k}: missing (stock has it)" for k in ref if k not in tr]
        errors += [f"{path}{k}: not in stock (remove it)" for k in tr if k not in ref]
        for k in ref:
            if k in tr:
                compare(ref[k], tr[k], f"{path}{k}.", font, errors)
    elif path.startswith("_meta."):
        if ref != tr:
            errors.append(f"{path[:-1]}: {tr!r}, stock has {ref!r}")
    elif isinstance(ref, str):
        name = path[:-1]
        if ref.strip() and not tr.strip():
            errors.append(f"{name}: empty, English is not")
        if PLACEHOLDER.findall(ref) != PLACEHOLDER.findall(tr):
            errors.append(f"{name}: placeholders {PLACEHOLDER.findall(ref)} in stock, {PLACEHOLDER.findall(tr)} here")
        missing = sorted({c for c in tr if c != "\n" and ord(c) not in font})
        if missing:
            errors.append(f"{name}: no glyph in the GUI font for {' '.join(missing)}")
    elif ref != tr:
        errors.append(f"{path[:-1]}: {tr!r}, stock has {ref!r}")


def strings(o):
    if isinstance(o, dict):
        for v in o.values():
            yield from strings(v)
    elif isinstance(o, str):
        yield o


def main():
    fonts = [cmap(os.path.join(RES, "font", f)) for f in ("Roboto-Medium.ttf", "Roboto-Bold.ttf")]
    font = fonts[0] & fonts[1]
    errors, ok = [], []

    # Stock languages that the hook mounts over must be drawable with Roboto.
    skip = re.search(r'GUII18N_SKIP="([^"]*)"', open(HOOK).read()).group(1).split()
    for path in sorted(glob.glob(os.path.join(RES, "locales/*.json")) + glob.glob(os.path.join(RES, "text/exception_*.json"))):
        code = os.path.basename(path)[:-5].replace("exception_", "")
        bad = {c for s in strings(load(path)) for c in s if c != "\n" and ord(c) not in font}
        if bad and code not in skip:
            errors.append(f"stock {code} needs its own font: add it to GUII18N_SKIP in {os.path.relpath(HOOK)}")
        if not bad and code in skip:
            errors.append(f"stock {code} is drawn with Roboto: remove it from GUII18N_SKIP in {os.path.relpath(HOOK)}")

    codes = sorted(os.path.basename(p)[:-5] for p in glob.glob(os.path.join(I18N, "locales/*.json")))
    for code in codes:
        before, counts = len(errors), []
        for pattern, kind in KINDS:
            ref = load(os.path.join(RES, pattern.format("en-GB")))
            path = os.path.join(I18N, pattern.format(code))
            if not os.path.exists(path):
                errors.append(f"{code}: {pattern.format(code)} is missing")
                continue
            found = []
            compare(ref, load(path), "", font, found)
            errors += [f"{code} {pattern.format(code)}: {e}" for e in found]
            counts.append(f"{sum(1 for _ in strings(ref))} {kind}")
        if len(errors) == before:
            ok.append(f"OK {code}: {', '.join(counts)} strings match stock")
    extra = {os.path.basename(p)[len("exception_"):-5] for p in glob.glob(os.path.join(I18N, "text/exception_*.json"))} - set(codes)
    errors += [f"{c}: exception file without a UI file" for c in sorted(extra)]

    options = set(re.findall(r"^          ([a-z]{2}-[A-Z]{2}):", open(YAML).read(), re.M))
    if options != set(codes):
        errors.append(f"{os.path.relpath(YAML)} offers {sorted(options)}, bundled languages are {codes}")

    print("\n".join(ok))
    if errors:
        print("!! gui-i18n translations do not match the stock firmware:")
        print("\n".join(f"   {e}" for e in errors))
        sys.exit(1)


main()
