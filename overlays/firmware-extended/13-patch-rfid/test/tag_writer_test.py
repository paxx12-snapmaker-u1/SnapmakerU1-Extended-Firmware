#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @BorjaLL

# Isolated test of filament_tag_writer's tag logic. The boundary is the raw_*
# tag interface of the patched fm175xx_reader, answered here by an NTAG memory
# model. Reader and Klipper integration is tested on a printer.
#
#   cd overlays/firmware-extended/13-patch-rfid/test && python3 tag_writer_test.py [--full]
#
# The tear and stop sweeps run representative cases; --full runs them all
# (about a minute).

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
FULL = '--full' in sys.argv[1:]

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
        self.fail_write = {}      # write number -> error answered instead
        self.fail_read = {}       # page -> error of its next READ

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
        if page in self.fail_read:
            return self.fail_read.pop(page), None
        if page >= n:
            return w.ERR_NO_TAG, None
        return 0, [t.mem[((page + i) % n) * 4 + j] for i in range(4) for j in range(4)]

    def raw_write_page(self, page, data):
        assert 4 <= page <= 127, page
        self.writes.append((page, list(data)))
        err = self.fail_write.get(len(self.writes))
        if err is not None:
            return err
        if self.on_write:
            self.on_write(page, data)
        self.active.mem[page * 4:page * 4 + 4] = bytes(data)
        return 0

def info(tag):
    return w.parse_tag_image(list(tag.mem[0:w.READER_IMAGE_BYTES]))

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

def short_payload(**kw):
    """A record under 255 bytes: 1-byte NDEF TLV length, short record (SR)."""
    fields = dict(type='PLA', color_hex='FFFFFF', brand='Short')
    fields.update(kw)
    return w.tlv_to_pages(w.encode_ndef_tlv(w.build_openspool_payload(fields)))

UID = [0x04, 0xA1, 0xB2, 0xC3, 0xD4, 0xE5, 0xF6]
PAGES = payload()
SHORT = short_payload()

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
        ("lock control TLV with length 3 at the end", [0] * 491 + [0x01, 0x03, 0xA0, 0x10, 0x44], True),
        ("lock and memory control TLVs, empty 3-byte NDEF length",
         [0x01, 0x03, 0xA0, 0x10, 0x44, 0x02, 0x03, 0x00, 0x00, 0x00, 0x03, 0xFF, 0x00, 0x00, 0xFE], True),
        ("review case 01 FF 01 EC skipping 492 bytes", [0x01, 0xFF, 0x01, 0xEC] + record, False),
        ("lock control TLV with length 2", [0x01, 0x02, 0xA0, 0x10, 0xFE], False),
        ("memory control TLV with length 4", [0x02, 0x04, 0x00, 0x00, 0x00, 0x00, 0xFE], False),
        ("lock control TLV with a 3-byte length 3", [0x01, 0xFF, 0x00, 0x03, 0xA0, 0x10, 0x44, 0xFE], False),
        ("3-byte NDEF length, not empty", [0x03, 0xFF, 0x00, 0x05, 1, 2, 3, 4, 5, 0xFE], False),
        ("reserved TLV 0x42 with length 0", [0x42, 0x00, 0xFE], False),
        ("reserved TLV 0xD2 after an empty NDEF", [0x03, 0x00, 0xD2, 0x10] + [0] * 16 + [0xFE], False),
        ("NDEF TLV header cut off at the end", [0] * 495 + [0x03], False),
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

def test_write_errors():
    print("errors during a page write or its read-back")
    # Write 3 is page 6 (writes: page 4 blank, 5, 6, ...); page 5 is read only
    # to check write 2, as the inspection reads 4, 8, 12, ...
    cases = [("collision answering write 3", {3: -25}, {}, False, 3),
             ("garbled answer to write 3", {3: -22}, {}, False, 3),
             ("wrong length answer to write 3", {3: -21}, {}, False, 3),
             ("collision reading back page 5", {}, {5: -25}, False, 2),
             ("garbled read-back of page 5", {}, {5: -22}, False, 2),
             ("no answer to write 3", {3: -20}, {}, True, None),
             ("NAK to write 3", {3: -30}, {}, True, None),
             ("no answer reading back page 5", {}, {5: -20}, True, None)]
    for desc, fail_write, fail_read, retried, writes in cases:
        tag = Tag(UID)
        f = Field(tag)
        f.fail_write, f.fail_read = dict(fail_write), dict(fail_read)
        res = write(f, tag, PAGES)
        if retried:
            check("%s: retried after reselection, written" % desc,
                  (isinstance(res, dict), info(tag) == res), (True, True))
        else:
            check("%s: job fails, no retry, tag reads empty" % desc,
                  ('not retried' in str(res), len(f.writes), info(tag)), (True, writes, None))

    # Reselection compares the user pages: a same-UID clone with other data
    # (OVERWRITE not given) is not written after a NAK
    record = [b for p in payload(type='ABS', brand='Clone') for b in p]
    for desc, mem in [("clone with an OpenSpool record", record),
                      ("clone with one other byte at page 100", None)]:
        tag = Tag(UID)
        f = Field(tag)
        clone = Tag(UID)
        if mem:
            clone.mem[16:16 + len(mem)] = bytes(mem)
        else:
            clone.mem[400] = 0x55
        before = bytes(clone.mem)
        orig = f.raw_write_page
        state = {'n': 0}

        def nak(page, data, f=f, clone=clone, orig=orig, state=state):
            state['n'] += 1
            if state['n'] == 3:
                f.field[0] = [clone]
                return w.ERR_WRITE_NAK
            return orig(page, data)
        f.raw_write_page = nak
        res = str(write(f, tag, PAGES))
        check("%s swapped in at a NAK: refused, clone unchanged" % desc,
              ('user pages differ' in res, bytes(clone.mem) == before), (True, True))
    # The page being retried may hold either value: a NAK whose data reached
    # the page still retries
    tag = Tag(UID)
    f = Field(tag)
    orig = f.raw_write_page
    state = {'n': 0}

    def nak_after_write(page, data, orig=orig, state=state):
        state['n'] += 1
        orig(page, data)
        return w.ERR_WRITE_NAK if state['n'] == 3 else 0
    f.raw_write_page = nak_after_write
    res = write(f, tag, PAGES)
    check("NAK although the page changed: retried, written", isinstance(res, dict), True)

def test_no_tag_and_start():
    print("no tag, and the start of the page writes")
    # A peek reports only NoTagError as no tag; every other failure is a fault
    other = [0x04, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66]
    for desc, field, no_tag in [("empty channel", Field(), True),
                                ("two tags", Field(Tag(UID), Tag(other)), False),
                                ("same tag on the sibling", None, False)]:
        if field is None:
            tag = Tag(UID)
            field = Field(tag)
            field.field[1] = [tag]
        try:
            w.inspect(field, 0)
            got = 'read'
        except w.NoTagError:
            got = 'no tag'
        except w.TagError:
            got = 'fault'
        check("%s: %s" % (desc, 'no tag' if no_tag else 'fault, not no tag'),
              got, 'no tag' if no_tag else 'fault')
    # `started` runs once the checks pass, before the first WRITE, and not
    # on a refusal
    for desc, tag, overwrite, starts in [
            ("empty tag", Tag(UID), False, True),
            ("tag with data, no OVERWRITE", None, False, False),
            ("NTAG213", Tag(UID, 'NTAG213'), True, False)]:
        if tag is None:
            tag = Tag(UID)
            write(Field(tag), tag, SHORT)
        f = Field(tag)
        calls = []
        try:
            w.write_tag(f, 0, tag.uid, PAGES, overwrite, lambda: None,
                        started=lambda: calls.append(len(f.writes)))
        except w.TagError:
            pass
        check("%s: started %s" % (desc, 'once, before any WRITE' if starts else 'not called'),
              calls, [0] if starts else [])

def test_inspect_guard():
    print("guard before every activation and READ of the inspection")
    for model in ('NTAG215', 'NTAG216'):
        stop_at = 0
        while True:
            stop_at += 1
            tag = Tag(UID, model)
            f = Field(tag)
            ops = []
            for name in ('raw_activate', 'raw_get_version', 'raw_read_pages'):
                def wrap(*a, fn=getattr(f, name), name=name):
                    ops.append(name)
                    return fn(*a)
                setattr(f, name, wrap)
            seen = {'guards': 0, 'ops': None}

            def guard(seen=seen, stop_at=stop_at, ops=ops):
                seen['guards'] += 1
                if seen['guards'] == stop_at:
                    seen['ops'] = len(ops)
                    raise w.TagError("cancelled")
            try:
                w.inspect(f, 0, guard=guard)
                break
            except w.TagError:
                if len(ops) != seen['ops']:
                    check("%s: stop at guard %d: no tag access after it" % (model, stop_at),
                          len(ops), seen['ops'])
                    break
        check("%s: one guard before each of %d activations and READs, no access after a stop"
              % (model, seen['guards']), len(ops) - ops.count('raw_get_version'), seen['guards'])

def test_guard():
    print("guard before every page write")
    n = len(PAGES) + 1
    stops = range(1, n) if FULL else (1, 2, n // 2, n - 1)
    for stop_at in stops:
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
        check("stopped after %d of %d writes: no write after the stop, tag reads empty"
              % (len(stops), n - 1), True, True)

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
    if not FULL:
        uids = uids[:2]  # the review case and one E1 10 in the head
    # Extended (03 FF ..) and short (03 6D D2 10) headers, old and new
    olds = [payload(type='PLA', brand='Old', subtype='S' * 30), payload(type='ABS', brand='Old'),
            short_payload(type='ABS', brand='Old')]
    bad = []
    states = 0
    for uid, old, new in itertools.product(uids, olds, (PAGES, SHORT)):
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
        new_info = write(f, tag, new, overwrite=True)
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
                got = w.parse_tag_image(list(m[0:w.READER_IMAGE_BYTES]))
                states += 1
                allowed = [None] + ([old_info] if m == initial else []) + ([new_info] if m == final else [])
                if got not in allowed:
                    bad.append((w.format_uid(uid), page, mask))
    check("%d UIDs x %d old x 2 new records, %d torn states: each reads empty, old or the complete new tag"
          % (len(uids), len(olds), states), bad, [])

def torn_states(tag, pages, overwrite=True):
    """Writes `pages`; returns (result, bad torn states, torn states). Every
    mix of old and new bytes of every page write must read as the tag
    before, as nothing, or as the written tag."""
    initial, old_info = bytes(tag.mem), info(tag)
    snapshots = []
    f = Field(tag)
    f.on_write = lambda page, data: snapshots.append((bytes(tag.mem), page, list(data)))
    res = write(f, tag, pages, overwrite)
    if not isinstance(res, dict):
        return res, [('written',) for _ in f.writes] + ([('changed',)] if bytes(tag.mem) != initial else []), 0
    final, bad, states = bytes(tag.mem), [], 0
    for mem, page, data in snapshots:
        for mask in range(16):
            m = bytearray(mem)
            for i in range(4):
                if mask >> i & 1:
                    m[page * 4 + i] = data[i]
            got = w.parse_tag_image(list(m[0:w.READER_IMAGE_BYTES]))
            states += 1
            if got not in (None, old_info, res):
                bad.append((page, mask, (got or {}).get('VENDOR')))
    return res, bad, states

def test_blank_tears():
    print("blank page 4 over an empty tag with a stale record further on")
    stale = [b for p in short_payload(type='ABS', brand='Stale') for b in p]
    # Review case: 03 00 00 FE torn to 03 00 00 00 by the 03 00 FE 00 blank
    tag = Tag(UID)
    tag.mem[16:20 + len(stale)] = bytes([0x03, 0x00, 0x00, 0xFE] + stale)
    check("03 00 00 FE + stale record reads as empty", (info(tag), w.user_area_empty(list(tag.mem[16:512]))),
          (None, True))
    m = bytearray(tag.mem)
    m[16:20] = bytes([0x03, 0x00, 0x00, 0x00])
    check("the torn state 03 00 00 00 would read the stale record",
          (w.parse_tag_image(list(m[0:w.READER_IMAGE_BYTES])) or {}).get('VENDOR'), 'Stale')
    res, bad, states = torn_states(tag, SHORT, overwrite=False)
    check("written without OVERWRITE, %d torn states: none reads the stale record" % states,
          (isinstance(res, dict), bad), (True, []))
    # Page 4 headers built from TLV bytes, the stale record at 3 places
    rnd = random.Random(3)
    alphabet = [0x00, 0x03, 0xFE, 0xFF, 0x01, 0xD2, 0x10]
    heads = [[0x03, 0x00, 0x00, 0xFE], [0x00, 0x03, 0x00, 0xFE], [0x00, 0x00, 0x00, 0xFE],
             [0xFE, 0x00, 0x00, 0x00], [0x00, 0x00, 0x03, 0x00], [0x03, 0x00, 0x03, 0x00]]
    if FULL:
        heads += [[rnd.choice(alphabet) for _ in range(4)] for _ in range(24)]
    counts = {'written': 0, 'refused': 0}
    bad_all, total = [], 0
    for head4, gap in itertools.product(heads, (0, 4, 8)):
        tag = Tag(UID)
        user = head4 + [0] * gap + stale
        tag.mem[16:16 + len(user)] = bytes(user)
        res, bad, states = torn_states(tag, SHORT)
        counts['written' if isinstance(res, dict) else 'refused'] += 1
        total += states
        bad_all += [(w.format_uid(head4), gap) + b for b in bad]
    check("%d page 4 headers x 3 stale offsets (%d written, %d refused), %d torn states: "
          "each reads as before, empty or new; a refusal writes nothing"
          % (len(heads), counts['written'], counts['refused'], total), bad_all, [])
    # No blank page 4 keeps every torn state safe: refused before any write
    saved = w.BLANK_HEADERS
    w.BLANK_HEADERS = ()
    tag = Tag(UID)
    tag.mem[16:16 + len(stale)] = bytes(stale)  # 03 6D D2 10 ...: page 4 kept is not safe
    before = bytes(tag.mem)
    f = Field(tag)
    res = str(write(f, tag, SHORT, overwrite=True))
    w.BLANK_HEADERS = saved
    check("OVERWRITE=1, no blank page 4 and the old one unsafe: refused, no WRITE frame",
          ('torn part way' in res, f.writes, bytes(tag.mem) == before), (True, [], True))

def test_retry_page():
    print("page being retried after reselection")
    other = [0x04, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66]
    # write 3 is page 6; it NAKs with the page holding: the new data (retried),
    # a third value, a byte mix of old and new
    for desc, value, ok in [("new data", 'new', True), ("old data", 'old', True),
                            ("a third value", [0x55, 0x55, 0x55, 0x55], False),
                            ("a mix of old and new bytes", 'mix', False)]:
        tag = Tag(UID)
        f = Field(tag)
        orig = f.raw_write_page
        state = {'n': 0}

        def nak(page, data, value=value, state=state, orig=orig, tag=tag):
            state['n'] += 1
            if state['n'] != 3:
                return orig(page, data)
            old = list(tag.mem[page * 4:page * 4 + 4])
            v = {'new': list(data), 'old': old,
                 'mix': [data[0], data[1]] + old[2:4]}.get(value, value) if isinstance(value, str) else value
            orig(page, v)
            return w.ERR_WRITE_NAK
        f.raw_write_page = nak
        res = str(write(f, tag, PAGES))
        if ok:
            check("page holds %s: retried, written" % desc, res.startswith('{'), True)
        else:
            check("page holds %s: refused, no write after it" % desc,
                  ('neither its old nor its new' in res, len(f.writes)), (True, 3))
    # Review case: a same-UID tag that differs only in page 4, by FD 01 AA FE,
    # answers after the first write (the blank page 4) NAKs
    tag = Tag(UID)
    clone = Tag(UID)
    clone.mem[16:20] = bytes([0xFD, 0x01, 0xAA, 0xFE])
    before = bytes(clone.mem)
    f = Field(tag)
    orig = f.raw_write_page

    def nak_swap(page, data, f=f, orig=orig):
        if len(f.writes) == 0:
            f.writes.append((page, list(data)))
            f.field[0] = [clone]
            return w.ERR_WRITE_NAK
        return orig(page, data)
    f.raw_write_page = nak_swap
    res = str(write(f, tag, PAGES))
    check("same-UID tag with FD 01 AA FE on page 4 after a NAK: refused, unchanged",
          ('neither its old nor its new' in res, bytes(clone.mem) == before), (True, True))

def test_ntag216_area():
    print("NTAG216 data area past page 127")
    record = [b for p in short_payload(type='ABS', brand='High') for b in p]
    for desc, at, data in [("OpenSpool record at page 128", 128, record),
                           ("one byte at page 221", 221, [0x55]),
                           ("NULL TLVs to page 127, then a proprietary TLV", 128, [0xFD, 0x01, 0x55, 0xFE])]:
        tag = Tag(UID, 'NTAG216')
        tag.mem[16:20] = bytes(4)  # NULL TLVs from page 4 on
        tag.mem[at * 4:at * 4 + len(data)] = bytes(data)
        f = Field(tag)
        res = w.inspect(f, 0)
        before = bytes(tag.mem)
        refused = str(write(f, tag, PAGES))
        check("%s: not empty, write without OVERWRITE refused, no WRITE frame" % desc,
              (res['empty'], refused.startswith('refused: tag already'), f.writes, bytes(tag.mem) == before),
              (False, True, [], True))
    tag = Tag(UID, 'NTAG216')
    f = Field(tag)
    pages_read = []
    orig = f.raw_read_pages
    f.raw_read_pages = lambda page: (pages_read.append(page), orig(page))[1]
    res = w.inspect(f, 0)
    check("blank NTAG216: empty, inspection reads the data area to page 221 (872 bytes)",
          (res['empty'], len(res['user']), 220 in pages_read,
           [p for p in pages_read if 221 <= p < tag.dyn]), (True, 872, True, []))
    check("NTAG216 password from page 200 refused",
          'password' in str(write(Field(Tag(UID, 'NTAG216', cfg0=[0x04, 0, 0, 200])),
                                  Tag(UID, 'NTAG216'), PAGES)), True)
    # A record read only by the 540-byte scan, past byte 512, is the tag before
    tag = Tag(UID, 'NTAG216')
    tag.mem[16:20] = bytes(4)
    tag.mem[540 - len(record):540] = bytes(record)
    old = (info(tag) or {}).get('VENDOR')
    res, bad, states = torn_states(tag, SHORT)
    check("NTAG216 record ending at byte 540, %d torn states: each reads as before, empty or new" % states,
          (old, isinstance(res, dict), bad), ('High', True, []))

def test_parser_lengths():
    print("NDEF TLVs in the parser")
    tag = Tag(UID)
    write(Field(tag), tag, payload(type='PLA', brand='B' * 32, subtype='S' * 32,
                                   additional_color_hexes=['ABCDEF'] * 4))
    check("long record uses a 3-byte TLV length", list(tag.mem[16:18]), [0x03, 0xFF])
    tag.mem[18:20] = bytes([0xFE, 0x00])
    check("header 03 FF FE 00 over a record does not parse", info(tag), None)

    # Review case: 03 6D D2 10 torn to 03 00 D2 10 over stale data that holds
    # an OpenSpool record where the reserved TLVs would lead
    short = [b for p in SHORT for b in p]
    stale = [b for p in short_payload(type='ABS', brand='Stale') for b in p]
    for skip in range(0, 200):
        tag = Tag(UID)
        image = short[:]
        image[1] = 0x00                     # 03 00 D2 10 ...
        image += [0] * (300 - len(image))
        at = 4 + 0x10 + skip                # where D2 10 leads, then further
        image[at:at + len(stale)] = stale
        tag.mem[16:16 + 300] = bytes(image[:300])
        if info(tag) is not None:
            check("03 00 D2 10 with stale data at user byte %d: does not parse" % at, info(tag), None)
            break
    else:
        check("03 00 D2 10 with stale data at 200 offsets: never parses", True, True)

    head = list(Tag(UID).mem[0:16])
    rec = list(w.encode_ndef_tlv(w.build_openspool_payload(
        dict(type='PETG', color_hex='123456', brand='Big'))))[2:-1]  # record only
    tlv = lambda body: ([0x03, len(body)] if len(body) < 0xFF
                        else [0x03, 0xFF, len(body) >> 8, len(body) & 0xFF]) + body + [0xFE]
    cases = [
        ("NULL TLVs before the NDEF TLV", [0x00, 0x00, 0x00] + tlv(rec), 'PETG'),
        ("lock control TLV, then the record", [0x01, 0x03, 0xA0, 0x10, 0x44] + tlv(rec), 'PETG'),
        ("lock control TLV with length 4 first", [0x01, 0x04, 0xA0, 0x10, 0x44, 0x00] + tlv(rec), None),
        ("lock control TLV with a 3-byte length", [0x01, 0xFF, 0x00, 0x03, 0xA0, 0x10, 0x44] + tlv(rec), None),
        ("reserved TLV 0x42 first", [0x42, 0x00] + tlv(rec), None),
        ("proprietary TLV first", [0xFD, 0x02, 0x11, 0x22] + tlv(rec), 'PETG'),
    ]
    for desc, user, expect in cases:
        got = w.parse_tag_image(head + user + [0] * (496 - len(user)))
        check("%s: %s" % (desc, expect or 'no record'), (got or {}).get('MAIN_TYPE'), expect)
    # NDEF length past the CC data area (NTAG215: 496 bytes from page 4)
    body = rec + [0] * (492 - len(rec))  # 4-byte TLV header + 492 = 496
    got = w.parse_tag_image(head + tlv(body)[:-1] + [0] * 20)
    check("NDEF TLV ending at the CC area end parses", (got or {}).get('MAIN_TYPE'), 'PETG')
    got = w.parse_tag_image(head + tlv(body + [0])[:-1] + [0] * 20)
    check("NDEF TLV one byte past the CC area end, within the data: no record", got, None)
    # NTAG216: a 525-byte message, of which the scan's 540-byte read holds
    # the first record, still reads as before the length check
    head216 = list(Tag(UID, 'NTAG216').mem[0:16])
    msg = [rec[0] & ~0x40 | 0x80] + rec[1:]  # MB, not ME
    msg += [0x52, 0x10, 0xFF] + [0x41] * (525 - len(msg) - 3)
    image = head216 + [0x03, 0xFF, 0x02, 0x0D] + msg + [0xFE]
    got = w.parse_tag_image(image[:540])
    check("NTAG216 525-byte message cut at the 540-byte scan read: first record parses",
          (got or {}).get('MAIN_TYPE'), 'PETG')
    # Review case: the read ends inside the header of a trailing record, as
    # 59 01 02 | (ID length cut off) after a 517-byte first record
    json_ = w.build_openspool_payload(dict(type='PETG', color_hex='123456', brand='Big'))
    bad = []
    for header in (0x59, 0x49, 0x51, 0x41):  # SR or not, IL or not
        for left in range(1, 9):  # bytes of the trailing record in the read
            body = json_ + b' ' * (520 - left - 22 - len(json_))
            first = [0x82, 16] + list(len(body).to_bytes(4, 'big')) + list(w.MIME_TYPE) + list(body)
            msg = first + ([header, 0x01, 0x02, 0x00, 0x00, 0x00, 0x00, 0x01] + [0x54] * 8)[:left + 8]
            image = head216 + [0x03, 0xFF] + list(len(msg).to_bytes(2, 'big')) + msg + [0xFE]
            if (w.parse_tag_image(image[:540]) or {}).get('MAIN_TYPE') != 'PETG':
                bad.append((hex(header), left))
    check("trailing record cut after 1-8 header bytes (SR/IL mixes): first record still parses",
          bad, [])

def test_inputs():
    print("parameters")
    for text in ('04A1B2C3D4E5F6', '04:A1:B2:C3:D4:E5:F6', 'a1b2c3d4'):
        check("UID %s accepted" % text, len(w.parse_uid(text)) in (4, 7), True)
    for text in ('04 A1 B2 C3 D4 E5 F6', '04A1B2C3D4E5F', '+4A1B2C3D4E5F6', '04A1B2C3D4E5FG'):
        check("UID %r refused" % text, _raises(lambda: w.parse_uid(text)), True)
    for text in ('+12345', '-12345', '0x1234', '12 345', '1234567', 'GGGGGG'):
        check("COLOR %r refused" % text, _raises(lambda: w.parse_color(text)), True)
    check("COLOR #a1b2c3 accepted", w.parse_color('#a1b2c3'), 'A1B2C3')
    for text in ('AA:BB:CC', '#AA:BB:CC'):
        check("COLOR %r with separators refused" % text, _raises(lambda: w.parse_color(text)), True)
    for value in (float('nan'), float('inf')):
        check("DIAMETER %r refused" % value, _raises(lambda: payload(diameter=value)), True)

def main():
    logging.disable(logging.CRITICAL)
    for test in (test_round_trip, test_emptiness, test_refusals, test_collisions_and_reselection,
                 test_write_errors, test_no_tag_and_start, test_inspect_guard, test_guard, test_tears, test_blank_tears,
                 test_retry_page, test_ntag216_area, test_parser_lengths, test_inputs):
        test()
    print("FAILED %d" % failures if failures else "OK")
    sys.exit(1 if failures else 0)

if __name__ == '__main__':
    main()
