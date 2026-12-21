#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Offline check for the OpenRFID Snapmaker decoder (issues #948, #835).
#
# Verifies, against a patched OpenRFID tree, that Snapmaker M1 tags with
# subtype codes 9-18 decode (they were rejected as "Unknown sub type
# code" before the fix) and that a still-unknown subtype code falls back
# to the base material ("Basic") instead of rejecting the whole tag.
#
# Usage:
#   python3 snapmaker_subtype_test.py <openrfid-tree-root>
#
# <openrfid-tree-root> is either an OpenRFID checkout's src/ directory or
# the installed tree (/usr/local/share/openrfid on the printer, or the
# build's $ROOTFS_DIR/usr/local/share/openrfid). The tree must contain
# the patched tag/snapmaker/ files.
#
# The test stubs the RSA signature check (real tag signatures cannot be
# forged for a test) and the `cryptography` package (not needed once the
# signature check is stubbed). It only exercises the subtype decoding
# path in processor.process_tag().

import logging
import sys
import types

# --- Stub out `cryptography`: only needed for signature verification,
# --- which this test stubs. The stubs are never called.
for _name in (
    "cryptography",
    "cryptography.hazmat",
    "cryptography.hazmat.primitives",
    "cryptography.hazmat.primitives.hashes",
    "cryptography.hazmat.primitives.serialization",
    "cryptography.hazmat.primitives.asymmetric",
    "cryptography.hazmat.primitives.asymmetric.padding",
    "cryptography.hazmat.backends",
    "cryptography.exceptions",
):
    sys.modules[_name] = types.ModuleType(_name)
sys.modules["cryptography.hazmat.primitives.hashes"].SHA256 = object
sys.modules["cryptography.hazmat.primitives.serialization"].load_pem_public_key = lambda *a, **k: None
sys.modules["cryptography.hazmat.primitives.asymmetric.padding"].PKCS1v15 = object
sys.modules["cryptography.hazmat.backends"].default_backend = lambda: None

class _InvalidSignature(Exception):
    pass
sys.modules["cryptography.exceptions"].InvalidSignature = _InvalidSignature


# Stock Klipper subtype table (Snapmaker/u1-klipper
# klippy/extras/filament_protocol.py) — the oracle this decoder must match.
STOCK_SUB_TYPES = {
    0: "Reserved", 1: "Basic", 2: "Matte", 3: "SnapSpeed", 4: "Silk",
    5: "Support", 6: "HF", 7: "95A", 8: "95A HF", 9: "90A", 10: "85A",
    11: "Wood", 12: "Translucent", 13: "Full Spectrum", 14: "Glow",
    15: "Rainbow", 16: "Marble", 17: "Starlight", 18: "Aero",
}

_passes = 0
_failures = 0


def check(desc, actual, expected):
    global _passes, _failures
    if actual == expected:
        print(f"  PASS  {desc}")
        _passes += 1
    else:
        print(f"  FAIL  {desc}  (expected {expected!r}, got {actual!r})")
        _failures += 1


def put_le16(buf, pos, value):
    buf[pos] = value & 0xFF
    buf[pos + 1] = (value >> 8) & 0xFF


def put_le32(buf, pos, value):
    for i in range(4):
        buf[pos + i] = (value >> (8 * i)) & 0xFF


def make_m1_tag(C, main_type_code, sub_type_code):
    """Synthetic 1024-byte M1 tag image (signature bytes left zeroed;
    the test stubs signature verification)."""
    buf = bytearray(1024)
    put_le16(buf, C.M1_PROTO_VERSION_POS, 1)
    buf[C.M1_PROTO_VENDOR_POS:C.M1_PROTO_VENDOR_POS + 16] = b"Snapmaker\x00\x00\x00\x00\x00\x00\x00"
    buf[C.M1_PROTO_MANUFACTURER_POS:C.M1_PROTO_MANUFACTURER_POS + 16] = b"Polymaker\x00\x00\x00\x00\x00\x00\x00"
    put_le16(buf, C.M1_PROTO_MAIN_TYPE_POS, main_type_code)
    put_le16(buf, C.M1_PROTO_SUB_TYPE_POS, sub_type_code)
    put_le16(buf, C.M1_PROTO_TRAY_POS, 0)
    buf[C.M1_PROTO_COLOR_NUMS_POS] = 1
    buf[C.M1_PROTO_ALPHA_POS] = 0  # alpha = 0xFF - 0
    buf[C.M1_PROTO_RGB_1_POS:C.M1_PROTO_RGB_1_POS + 3] = bytes((0xFF, 0x00, 0x00))
    put_le16(buf, C.M1_PROTO_DIAMETER_POS, 175)
    put_le16(buf, C.M1_PROTO_WEIGHT_POS, 1000)
    put_le16(buf, C.M1_PROTO_LENGTH_POS, 0)
    put_le16(buf, C.M1_PROTO_DRY_TEMP_POS, 0)
    put_le16(buf, C.M1_PROTO_DRY_TIME_POS, 0)
    put_le16(buf, C.M1_PROTO_HOTEND_MAX_TEMP_POS, 220)
    put_le16(buf, C.M1_PROTO_HOTEND_MIN_TEMP_POS, 200)
    put_le16(buf, C.M1_PROTO_BED_TYPE_POS, 0)
    put_le16(buf, C.M1_PROTO_BED_TEMP_POS, 60)
    put_le16(buf, C.M1_PROTO_FIRST_LAYER_TEMP_POS, 200)
    put_le16(buf, C.M1_PROTO_OTHER_LAYER_TEMP_POS, 200)
    put_le32(buf, C.M1_PROTO_SKU_POS, 12345)
    buf[C.M1_PROTO_UID_POS:C.M1_PROTO_UID_POS + 4] = bytes((0xD0, 0x4C, 0x71, 0x6A))
    return bytes(buf)


def main():
    if len(sys.argv) != 2:
        print("Usage: python3 snapmaker_subtype_test.py <openrfid-tree-root>")
        sys.exit(2)
    sys.path.insert(0, sys.argv[1])

    from reader.scan_result import ScanResult
    from tag.tag_types import TagType
    from tag.snapmaker import constants as C
    from tag.snapmaker.processor import SnapmakerTagProcessor

    logging.basicConfig(level=logging.WARNING)

    proc = SnapmakerTagProcessor({"__name": "snapmaker_tag_processor"})
    # No real Snapmaker auth key is available to a test; enable the
    # processor directly and stub the RSA signature check. Only the
    # subtype decoding path is under test here.
    proc.enabled = True
    proc._SnapmakerTagProcessor__verify_signature = lambda data: (True, 0)

    scan = ScanResult(TagType.MifareClassic1k, bytes((0xD0, 0x4C, 0x71, 0x6A)),
                      bytes((0x04, 0x00)), bytes((0x87,)), bytes((0x08,)))

    print("\n=== Subtype codes 0-18 decode to the stock Klipper names ===")
    for code, name in sorted(STOCK_SUB_TYPES.items()):
        tag = make_m1_tag(C, C.FILAMENT_PROTO_MAIN_TYPE_PLA, code)
        result = proc.process_tag(scan, tag)
        check(f"subtype {code} decodes",
              result.modifiers if result is not None else None, [name])

    print("\n=== Issue reproducers: #948 subtype 13, #835 subtypes 11/12 ===")
    result = proc.process_tag(scan, make_m1_tag(C, C.FILAMENT_PROTO_MAIN_TYPE_PLA, 13))
    check("#948 PLA Full Spectrum decodes",
          (result.type, result.modifiers) if result else None,
          ("PLA", ["Full Spectrum"]))
    result = proc.process_tag(scan, make_m1_tag(C, C.FILAMENT_PROTO_MAIN_TYPE_PLA, 11))
    check("#835 PLA WOOD decodes",
          (result.type, result.modifiers) if result else None,
          ("PLA", ["Wood"]))
    result = proc.process_tag(scan, make_m1_tag(C, C.FILAMENT_PROTO_MAIN_TYPE_PETG, 12))
    check("#835 PETG Translucent decodes",
          (result.type, result.modifiers) if result else None,
          ("PETG", ["Translucent"]))

    print("\n=== Unknown subtype falls back to base material, tag not rejected ===")
    for code in (19, 99, 255):
        result = proc.process_tag(scan, make_m1_tag(C, C.FILAMENT_PROTO_MAIN_TYPE_PLA, code))
        check(f"unknown subtype {code} returns a filament",
              result is not None, True)
        check(f"unknown subtype {code} keeps base material PLA",
              result.type if result else None, "PLA")
        check(f"unknown subtype {code} modifier is Basic",
              result.modifiers if result else None, ["Basic"])
    result = proc.process_tag(scan, make_m1_tag(C, C.FILAMENT_PROTO_MAIN_TYPE_PETG, 99))
    check("unknown subtype on PETG keeps base material PETG",
          (result.type, result.modifiers) if result else None,
          ("PETG", ["Basic"]))

    print(f"\n{'OK' if _failures == 0 else 'FAILED'}  {_passes} passed, {_failures} failed")
    sys.exit(0 if _failures == 0 else 1)


if __name__ == "__main__":
    main()
