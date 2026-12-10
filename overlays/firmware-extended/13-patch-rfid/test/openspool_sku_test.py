#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
#
# Offline check for the OpenSpool SKU derivation in
# filament_protocol_ndef.openspool_parse_payload.
#
# OpenSpool tags carry no SKU, so every one used to decode as official
# SKU 0 and print_task_config's dedup guard (same SKU + same OFFICIAL)
# swallowed spool swaps. The parser now derives a stable per-tag SKU
# from the card UID, so distinct tags differ.
#
# Run from this directory (same precondition as the app/cli.py tool):
#   python3 openspool_sku_test.py
# Requires the stock klippy extras to be importable via the app package
# (unpacked firmware under tmp/extracted/, see test/app/__init__.py).

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

try:
    from app import filament_protocol
    from app import filament_protocol_ndef
except ImportError as e:
    print("Import failed (%s)." % e)
    print("This test needs the stock klippy extras on the app package path:")
    print("unpack a firmware build first (see test/app/__init__.py).")
    sys.exit(2)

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


UID_A = [0x04, 0xA1, 0xB2, 0xC3, 0xD4, 0xE5, 0xF6]  # 7-byte NTAG UID
UID_B = [0x04, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66]  # a different spool
UID_M1 = [0xD0, 0x4C, 0x71, 0x6A]                    # 4-byte M1 UID


def parse(payload, uid=None):
    if uid is None:
        return filament_protocol_ndef.openspool_parse_payload(payload)
    return filament_protocol_ndef.openspool_parse_payload(payload, uid)


def main():
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "openspool-pla-basic.json"), "rb") as f:
        payload = f.read()

    print("\n=== Distinct OpenSpool tags get distinct, stable, non-zero SKUs ===")
    err, info_a = parse(payload, UID_A)
    check("parse with UID A succeeds", err, filament_protocol.FILAMENT_PROTO_OK)
    check("SKU for UID A is non-zero", info_a["SKU"] != 0, True)
    check("UID A is recorded", info_a["CARD_UID"], UID_A)

    err, info_a2 = parse(payload, UID_A)
    check("same UID gives the same SKU", info_a2["SKU"], info_a["SKU"])

    err, info_b = parse(payload, UID_B)
    check("parse with UID B succeeds", err, filament_protocol.FILAMENT_PROTO_OK)
    check("different UID gives a different SKU", info_b["SKU"] != info_a["SKU"], True)

    err, info_m1 = parse(payload, UID_M1)
    check("4-byte UID gives a non-zero SKU", info_m1["SKU"] != 0, True)
    check("4-byte UID gives a different SKU from UID A",
          info_m1["SKU"] != info_a["SKU"], True)

    print("\n=== No UID means no derived SKU (unchanged behaviour) ===")
    err, info_none = parse(payload)
    check("parse with no UID succeeds", err, filament_protocol.FILAMENT_PROTO_OK)
    check("no UID keeps SKU 0", info_none["SKU"], 0)
    err, info_empty = parse(payload, [])
    check("empty UID keeps SKU 0", info_empty["SKU"], 0)

    print("\n=== Decode itself is unchanged ===")
    check("VENDOR still parsed", info_a["VENDOR"], info_none["VENDOR"])
    check("MAIN_TYPE still parsed", info_a["MAIN_TYPE"], info_none["MAIN_TYPE"])
    check("tag still official", info_a["OFFICIAL"], True)

    print(f"\n{'OK' if _failures == 0 else 'FAILED'}  {_passes} passed, {_failures} failed")
    sys.exit(0 if _failures == 0 else 1)


if __name__ == "__main__":
    main()
