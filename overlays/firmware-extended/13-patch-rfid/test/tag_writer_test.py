#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @BorjaLL

# Isolated test of filament_tag_writer's tag logic. The boundary is the raw_*
# tag interface of the patched fm175xx_reader, answered here by an NTAG memory
# model. Reader and Klipper integration is tested on a printer.
#
#   cd overlays/firmware-extended/13-patch-rfid/test && python3 tag_writer_test.py

import itertools
import logging
import random
import sys
import types

import app

try:
    from app import filament_protocol
except ImportError:
    # Stock module, in tmp/extracted after `./dev.sh make extract`. Only the
    # names filament_protocol_ndef reads.
    filament_protocol = types.ModuleType('app.filament_protocol')
    filament_protocol.FILAMENT_PROTO_OK = 0
    filament_protocol.FILAMENT_PROTO_ERR = -1
    filament_protocol.FILAMENT_PROTO_PARAMETER_ERR = -2
    filament_protocol.FILAMENT_PROTO_SIGN_CHECK_ERR = -3
    filament_protocol.FILAMENT_PROTO_COLOR_NUMS_MAX = 5
    filament_protocol.FILAMENT_INFO_STRUCT = {}
    sys.modules['app.filament_protocol'] = app.filament_protocol = filament_protocol
from app import filament_tag_writer as w

failures = 0

def check(desc, actual, expected):
    global failures
    ok = actual == expected
    failures += not ok
    print("  %s  %s%s" % ('PASS' if ok else 'FAIL', desc,
                          '' if ok else '  (expected %r, got %r)' % (expected, actual)))

# NTAG layouts: GET_VERSION size byte, pages, CC size byte, dynamic lock page
LAYOUT = {'NTAG213': (0x0F, 45, 0x12, 0x28), 'NTAG215': (0x11, 135, 0x3E, 0x82),
          'NTAG216': (0x13, 231, 0x6D, 0xE2)}

class Tag:
    """Memory and answers of one NTAG21x, per the NXP datasheet."""
    def __init__(self, uid, model='NTAG215', version=None, cc=None, cfg0=None, sak=0):
        size, pages, cc_size, dyn = LAYOUT[model]
        self.uid, self.sak, self.dyn = list(uid), sak, dyn
        self.version = version or [0x00, 0x04, 0x04, 0x02, 0x01, 0x00, size, 0x03]
        u = self.uid
        m = bytearray(pages * 4)
        m[0:16] = bytes([u[0], u[1], u[2], 0x88 ^ u[0] ^ u[1] ^ u[2], u[3], u[4], u[5], u[6],
                         u[3] ^ u[4] ^ u[5] ^ u[6], 0x48, 0, 0] + (cc or [0xE1, 0x10, cc_size, 0]))
        m[16:20] = bytes(w.BLANK_HEADER)
        m[dyn * 4 + 3] = 0xBD
        m[dyn * 4 + 4:dyn * 4 + 12] = bytes((cfg0 or [0x04, 0, 0, 0xFF]) + [0, 0x05, 0, 0])
        self.mem = m

class Field:
    """The raw_* interface on tag models; `field[channel]` lists the tags there."""
    def __init__(self, *tags, channel=0):
        self.field = {c: [] for c in range(4)}
        self.field[channel] = list(tags)
        self.active = None
        self.writes = []          # (page, data) of every WRITE frame
        self.on_write = None      # hook(page, data) before a write reaches memory

    def raw_activate(self, channel):
        tags = self.field[channel]
        self.active = None
        if not tags:
            return w.ERR_NO_TAG, None, None
        if len(tags) > 1:
            return -25, None, None  # collision
        self.active = tags[0]
        return 0, list(tags[0].uid), tags[0].sak

    def raw_get_version(self):
        return list(self.active.version) if self.active and self.active.sak == 0 else None

    def raw_read_pages(self, page):
        t = self.active
        n = len(t.mem) // 4 if t else 0
        if page >= n:
            return None
        return [t.mem[((page + i) % n) * 4 + j] for i in range(4) for j in range(4)]

    def raw_write_page(self, page, data):
        assert 4 <= page <= 127, page
        self.writes.append((page, list(data)))
        if self.on_write:
            self.on_write(page, data)
        self.active.mem[page * 4:page * 4 + 4] = bytes(data)
        return 0

def info(tag):
    return w.parse_tag_image(list(tag.mem[0:512]))

def payload(**kw):
    fields = dict(type='PETG', color_hex='1A2B3C', brand='Elegoo', subtype='Rapid',
                  min_temp=230, max_temp=260, bed_min_temp=70, alpha=200, weight=1000,
                  diameter=1.75, additional_color_hexes=['FF0000', '00FF00'])
    fields.update(kw)
    return w.tlv_to_pages(w.encode_ndef_tlv(w.build_openspool_payload(fields)))

def write(field, tag, pages, overwrite=False, guard=lambda: None):
    try:
        return w.write_tag(field, 0, tag.uid, pages, overwrite, guard)
    except w.TagError as e:
        return 'refused: %s' % e

UID = [0x04, 0xA1, 0xB2, 0xC3, 0xD4, 0xE5, 0xF6]
PAGES = payload()

def test_round_trip():
    print("round trip")
    for model in ('NTAG215', 'NTAG216'):
        tag = Tag(UID, model)
        before = bytes(tag.mem)
        f = Field(tag)
        res = write(f, tag, PAGES)
        got = info(tag)
        check("%s: written tag parses as PETG Elegoo #1A2B3C" % model,
              (got or {}).get('MAIN_TYPE'), 'PETG')
        check("%s: result is the parse" % model, res, got)
        check("%s: page 4 written first and last, nothing outside 4..127" % model,
              (f.writes[0], f.writes[-1][0], {p for p, _ in f.writes} <= set(range(4, 128))),
              ((4, w.BLANK_HEADER), 4, True))
        check("%s: pages 0-3 and configuration unchanged" % model,
              (tag.mem[0:16], tag.mem[tag.dyn * 4:]), (before[0:16], before[tag.dyn * 4:]))
    check("data past page 127 refused", _raises(lambda: payload(brand='B' * 32, subtype='S' * 32,
          additional_color_hexes=['ABCDEF'] * 4, type='X' * 32 + 'Y' * 300)), True)

def _raises(fn, exc=(ValueError, w.TagError)):
    try:
        fn()
    except exc:
        return True
    return False

def test_emptiness():
    print("emptiness")
    record = [b for p in PAGES for b in p]
    cases = [
        ("blank 03 00 FE", w.BLANK_HEADER, True),
        ("all zero", [0] * 16, True),
        ("lock control TLV, then empty NDEF", [0x01, 0x03, 0xA0, 0x10, 0x44, 0x03, 0x00, 0xFE], True),
        ("empty NDEF, then an OpenSpool record", [0x03, 0x00] + record, False),
        ("empty NDEF, then a proprietary TLV", [0x03, 0x00, 0xFD, 0x01, 0x55, 0xFE], False),
        ("unknown TLV", [0x42, 0x00, 0xFE], False),
        ("lock control TLV running off the end", [0] * 493 + [0x01, 0x30, 0x00], False),
    ]
    for desc, data, empty in cases:
        data = data + [0] * (496 - len(data))
        check("%s: %s" % (desc, 'empty' if empty else 'not empty'), w.user_area_empty(data), empty)
    # Review case: 03 00 followed by a readable record is refused without OVERWRITE
    tag = Tag(UID)
    tag.mem[16:16 + 2 + len(record)] = bytes([0x03, 0x00] + record)
    before = bytes(tag.mem)
    f = Field(tag)
    check("03 00 + record: write without OVERWRITE refused, nothing written",
          (str(write(f, tag, payload(type='PLA'))).startswith('refused: tag already'), f.writes,
           bytes(tag.mem) == before), (True, [], True))

def test_refusals():
    print("refusals")
    nt3h = [0x00, 0x04, 0x04, 0x05, 0x02, 0x01, 0x13, 0x03]
    cases = [
        ("NTAG213", Tag(UID, 'NTAG213'), 'NTAG213'),
        ("NTAG I2C GET_VERSION", Tag(UID, 'NTAG216', version=nt3h), 'GET_VERSION'),
        ("MIFARE Classic SAK", Tag(UID[:4] + [0, 0, 0], sak=0x08), 'MIFARE'),
        ("CC version 1.2", Tag(UID, cc=[0xE1, 0x12, 0x3E, 0x00]), 'capability'),
        ("NTAG216 CC on NTAG215", Tag(UID, cc=[0xE1, 0x10, 0x6D, 0x00]), 'capability'),
        ("read-only CC", Tag(UID, cc=[0xE1, 0x10, 0x3E, 0x0F]), 'capability'),
        ("password from page 16", Tag(UID, cfg0=[0x04, 0, 0, 0x10]), 'password'),
        ("UID mirror on", Tag(UID, cfg0=[0x44, 0, 0x10, 0xFF]), 'mirror'),
        ("UID byte 0 E1", Tag([0xE1, 0x10, 0x3E, 0, 0, 0, 0]), 'E1'),
    ]
    static = Tag(UID)
    static.mem[10] = 0x08
    dyn = Tag(UID)
    dyn.mem[dyn.dyn * 4] = 0x01
    cases += [("static lock bits", static, 'static lock'), ("dynamic lock bits", dyn, 'dynamic lock')]
    for desc, tag, word in cases:
        before = bytes(tag.mem)
        f = Field(tag)
        res = str(write(f, tag, PAGES, overwrite=True))
        check("%s refused, no WRITE frame" % desc,
              (res.startswith('refused') and word in res, f.writes, bytes(tag.mem) == before),
              (True, [], True))

def test_collisions_and_reselection():
    print("collisions, sibling channel, reselection")
    other = [0x04, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66]
    for desc, sibling, ok in [("sibling empty", [], True),
                              ("other tag on sibling", [Tag(other)], True),
                              ("same tag on sibling", ['same'], False),
                              ("collision on sibling", [Tag(other), Tag(UID)], False)]:
        tag = Tag(UID)
        f = Field(tag)
        f.field[1] = [tag if t == 'same' else t for t in sibling]
        res = write(f, tag, PAGES)
        check("%s: %s" % (desc, 'written' if ok else 'refused, no WRITE frame'),
              isinstance(res, dict) if ok else (str(res).startswith('refused'), f.writes),
              True if ok else (True, []))
    tag = Tag(UID)
    f = Field(tag, Tag(other))
    check("two tags on the channel refused", str(write(f, tag, PAGES)).startswith('refused'), True)

    # A write NAK forces reselection; a same-UID NTAG213 now answers
    for desc, swap in [("NTAG213 with the same UID", Tag(UID, 'NTAG213')),
                       ("NTAG215 with other configuration", Tag(UID, cfg0=[0x04, 0, 0, 0xF0])),
                       ("collision", None)]:
        tag = Tag(UID)
        f = Field(tag)
        orig = f.raw_write_page
        state = {'n': 0}

        def nak(page, data, swap=swap, f=f, orig=orig, state=state):
            state['n'] += 1
            if state['n'] == 3:
                f.field[0] = [swap] if swap else [tag, Tag(other)]
                return -30
            return orig(page, data)
        f.raw_write_page = nak
        res = str(write(f, tag, PAGES))
        check("reselection finds %s: refused, no write after it" % desc,
              (res.startswith('refused'), len(f.writes)), (True, 2))

def test_guard():
    print("guard before every page write")
    n = len(PAGES) + 1
    for stop_at in range(1, n):
        tag = Tag(UID)
        f = Field(tag)
        calls = {'writes': 0}
        f.on_write = lambda p, d, c=calls: c.__setitem__('writes', c['writes'] + 1)

        def guard(c=calls, stop_at=stop_at):
            if c['writes'] >= stop_at:
                raise w.TagError("cancelled")
        res = write(f, tag, PAGES, guard=guard)
        if (len(f.writes), info(tag)) != (stop_at, None):
            check("stop after write %d: no more writes, tag reads empty" % stop_at,
                  (len(f.writes), info(tag)), (stop_at, None))
            break
    else:
        check("stopped after each of %d writes: no write after the stop, tag reads empty" % (n - 1),
              True, True)

def adversarial_uids():
    """UIDs whose bytes in pages 0-2 contain E1 10, E1 11 or E1 40 at every
    offset, as found by the parser's CC search, plus the review case."""
    rnd = random.Random(1)
    uids = [[0x04, 0xE1, 0x10, 0x22, 0xFD, 0x11, 0x80]]
    for pos, v, _ in itertools.product(range(1, 8), (0x10, 0x11, 0x40), range(2)):
        u = [0x04] + [rnd.randrange(256) for _ in range(6)]
        if pos == 2:    # u2, BCC0
            u[2], u[1] = 0xE1, 0x88 ^ 0x04 ^ 0xE1 ^ v
        elif pos == 3:  # BCC0, u3
            u[1], u[3] = 0x88 ^ 0x04 ^ u[2] ^ 0xE1, v
        elif pos == 7:  # u6, BCC1
            u[6], u[3] = 0xE1, v ^ u[4] ^ u[5] ^ 0xE1
        else:           # u1..u6 at head bytes 1, 2, 4, 5, 6
            i = {1: 1, 4: 3, 5: 4, 6: 5}[pos]
            u[i], u[i + 1] = 0xE1, v
        assert Tag(u).mem[pos:pos + 2] == bytes([0xE1, v])
        uids.append(u)
    return uids

def test_tears():
    print("tear at every write, every byte mix of the torn page, adversarial UIDs")
    uids = adversarial_uids()
    olds = [payload(type='PLA', brand='Old', subtype='S' * 30), payload(type='ABS', brand='Old')]
    bad = []
    states = 0
    for uid, old in itertools.product(uids, olds):
        tag = Tag(uid)
        f = Field(tag)
        if not isinstance(write(f, tag, old), dict):
            bad.append(('old write', uid))
            continue
        initial = bytes(tag.mem)
        old_info = info(tag)
        snapshots = []
        f = Field(tag)
        f.on_write = lambda page, data, f=f: snapshots.append((bytes(f.active.mem), page, list(data)))
        new_info = write(f, tag, PAGES, overwrite=True)
        final = bytes(tag.mem)
        if not isinstance(new_info, dict):
            bad.append(('write', uid, new_info))
            continue
        for mem, page, data in snapshots:
            for mask in range(16):
                m = bytearray(mem)
                for i in range(4):
                    if mask >> i & 1:
                        m[page * 4 + i] = data[i]
                got = w.parse_tag_image(list(m[0:512]))
                states += 1
                allowed = [None] + ([old_info] if m == initial else []) + ([new_info] if m == final else [])
                if got not in allowed:
                    bad.append((w.format_uid(uid), page, mask))
    check("%d UIDs x %d old records, %d torn states: each reads empty, old or the complete new tag"
          % (len(uids), len(olds), states), bad, [])

def test_parser_lengths():
    print("NDEF length beyond the data")
    tag = Tag(UID)
    write(Field(tag), tag, payload(type='PLA', brand='B' * 32, subtype='S' * 32,
                                   additional_color_hexes=['ABCDEF'] * 4))
    check("long record uses a 3-byte TLV length", list(tag.mem[16:18]), [0x03, 0xFF])
    tag.mem[18:20] = bytes([0xFE, 0x00])
    check("header 03 FF FE 00 over a record does not parse", info(tag), None)

def test_inputs():
    print("parameters")
    for text in ('04A1B2C3D4E5F6', '04:A1:B2:C3:D4:E5:F6', 'a1b2c3d4'):
        check("UID %s accepted" % text, len(w.parse_uid(text)) in (4, 7), True)
    for text in ('04 A1 B2 C3 D4 E5 F6', '04A1B2C3D4E5F', '+4A1B2C3D4E5F6', '04A1B2C3D4E5FG'):
        check("UID %r refused" % text, _raises(lambda: w.parse_uid(text)), True)
    for text in ('+12345', '-12345', '0x1234', '12 345', '1234567', 'GGGGGG'):
        check("COLOR %r refused" % text, _raises(lambda: w.parse_color(text)), True)
    check("COLOR #a1b2c3 accepted", w.parse_color('#a1b2c3'), 'A1B2C3')
    for value in (float('nan'), float('inf')):
        check("DIAMETER %r refused" % value, _raises(lambda: payload(diameter=value)), True)

def main():
    logging.disable(logging.CRITICAL)
    for test in (test_round_trip, test_emptiness, test_refusals, test_collisions_and_reselection,
                 test_guard, test_tears, test_parser_lengths, test_inputs):
        test()
    print("FAILED %d" % failures if failures else "OK")
    sys.exit(1 if failures else 0)

if __name__ == '__main__':
    main()
