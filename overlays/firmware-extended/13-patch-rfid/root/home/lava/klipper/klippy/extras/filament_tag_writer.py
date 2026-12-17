# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @BorjaLL

# Writes OpenSpool tags to NTAG215/216 through the built-in FM175xx reader.
# Loaded by `fm175xx_reader` (13-patch-rfid patch 10). Tag access runs as a
# raw job on the reader thread; see docs/design/rfid.md#writing-tags.

import json
import logging

from . import filament_protocol
from . import filament_protocol_ndef

# Pages this writer may change: user memory present on both NTAG215 and NTAG216
USER_FIRST_PAGE = 4
USER_LAST_PAGE = 127
BLANK_HEADER = [0x03, 0x00, 0xFE, 0x00]  # empty NDEF message, then terminator
MIME_TYPE = b'application/json'

# GET_VERSION storage size byte -> (name, CC size byte, dynamic lock page)
NTAG_MODELS = {
    0x11: ('NTAG215', 0x3E, 0x82),
    0x13: ('NTAG216', 0x6D, 0xE2),
}
NTAG213_STORAGE_SIZE = 0x0F
SAK_NTAG = 0x00
SAK_MIFARE_CLASSIC_1K = 0x08

# print_stats states in which tags may be written; anything else is refused
IDLE_PRINT_STATES = ('standby', 'complete', 'cancelled', 'error')

WRITE_RETRIES = 3
PEEK_TIMEOUT = 30.
WRITE_TIMEOUT = 120.

class TagError(Exception):
    pass

def format_uid(uid):
    return ''.join('%02X' % b for b in uid)

def parse_uid(text):
    text = text.replace(':', '').strip()
    if len(text) not in (8, 14, 20):
        raise ValueError("UID must be 4, 7 or 10 bytes in hex")
    return list(bytes.fromhex(text))

def parse_color(text):
    text = text.strip().lstrip('#').upper()
    if len(text) != 6:
        raise ValueError("colour must be RRGGBB")
    int(text, 16)
    return text

def build_openspool_payload(fields):
    """OpenSpool JSON (openspool.io/rfid.html) plus the U1 extended fields
    read by filament_protocol_ndef. `fields` keys: type, color_hex, brand,
    subtype, min_temp, max_temp, bed_min_temp, bed_max_temp, alpha, weight,
    diameter, additional_color_hexes."""
    data = {'protocol': 'openspool', 'version': '1.0',
            'type': fields['type'], 'color_hex': fields['color_hex'],
            'brand': fields.get('brand') or 'Generic'}
    for key in ('min_temp', 'max_temp', 'bed_min_temp', 'bed_max_temp'):
        if fields.get(key) is not None:
            data[key] = str(int(fields[key]))
    for key in ('subtype', 'alpha', 'weight', 'diameter'):
        if fields.get(key) is not None:
            data[key] = fields[key]
    if fields.get('additional_color_hexes'):
        data['additional_color_hexes'] = list(fields['additional_color_hexes'])
    return json.dumps(data, separators=(',', ':')).encode('ascii')

def encode_ndef_tlv(payload):
    """One NDEF MIME record (TNF 2) in an NDEF message TLV, then a terminator TLV."""
    if len(payload) < 256:
        record = bytes([0xD2, len(MIME_TYPE), len(payload)])  # MB ME SR, TNF 2
    else:
        record = bytes([0xC2, len(MIME_TYPE)]) + len(payload).to_bytes(4, 'big')
    record += MIME_TYPE + payload
    if len(record) < 0xFF:
        tlv = bytes([0x03, len(record)])
    else:
        tlv = bytes([0x03, 0xFF]) + len(record).to_bytes(2, 'big')
    return tlv + record + b'\xFE'

def tlv_to_pages(tlv):
    data = bytes(tlv) + b'\x00' * (-len(tlv) % 4)
    pages = [list(data[i:i + 4]) for i in range(0, len(data), 4)]
    if USER_FIRST_PAGE + len(pages) - 1 > USER_LAST_PAGE:
        raise TagError("tag data is %d bytes, at most %d fit"
                       % (len(tlv), (USER_LAST_PAGE - USER_FIRST_PAGE + 1) * 4))
    return pages

def user_area_empty(data):
    """True when user memory holds no NDEF message and no unknown TLV."""
    i = 0
    while i < len(data):
        tag = data[i]
        if tag == 0x00:  # NULL TLV
            i += 1
        elif tag == 0xFE:  # terminator
            return True
        elif tag == 0x03:  # NDEF message
            return i + 1 < len(data) and data[i + 1] == 0x00
        elif tag in (0x01, 0x02) and i + 1 < len(data) and data[i + 1] < 0xFF:
            i += 2 + data[i + 1]  # lock / memory control TLV
        else:
            return False
    return True

def parse_tag_image(image):
    error, info = filament_protocol_ndef.ndef_proto_data_parse(list(image))
    if error != filament_protocol.FILAMENT_PROTO_OK:
        return None
    return info

def describe(info):
    return "%s %s %s #%06X" % (info.get('VENDOR'), info.get('MAIN_TYPE'),
                               info.get('SUB_TYPE'), info.get('RGB_1', 0))

# Tag operations. They run on the reader thread through the raw_* methods of
# fm175xx_reader and raise TagError on any refusal or failure.

def activate(reader, channel, uid=None):
    err, got, sak = reader.raw_activate(channel)
    if err != 0 or got is None:
        raise TagError("no single tag answered on channel %d (error %d)"
                       % (channel, err))
    if uid is not None and got != uid:
        raise TagError("tag UID changed on channel %d: expected %s, got %s"
                       % (channel, format_uid(uid), format_uid(got)))
    return got, sak

def read_pages(reader, first, last):
    data = []
    for page in range(first, last + 1, 4):
        block = reader.raw_read_pages(page)
        if block is None:
            raise TagError("read of page %d failed" % page)
        data += block
    return data[:(last - first + 1) * 4]

def check_sibling(reader, channel, uid):
    # Channels 0/1 and 2/3 share one reader chip; the other coil can wake the
    # same tag, so a tag seen on both is refused.
    err, got, _ = reader.raw_activate(channel ^ 1)
    if err == 0 and got == uid:
        raise TagError("tag %s also answers on channel %d" % (format_uid(uid), channel ^ 1))

def inspect(reader, channel, uid=None):
    """Identify the tag on `channel`. Returns a dict; 'reason' is None when
    the tag may be written."""
    uid, sak = activate(reader, channel, uid)
    check_sibling(reader, channel, uid)
    uid, sak = activate(reader, channel, uid)
    res = {'uid': uid, 'model': 'unknown', 'reason': None, 'empty': None,
           'info': None, 'last_page': None}
    if sak == SAK_MIFARE_CLASSIC_1K:
        res['model'] = 'MIFARE Classic'
        res['reason'] = "MIFARE Classic tags are not written"
        return res
    if sak != SAK_NTAG:
        res['reason'] = "unknown tag type (SAK 0x%02X)" % sak
        return res
    version = reader.raw_get_version()
    if version is None or len(version) != 8 or version[1] != 0x04 or version[2] != 0x04:
        res['reason'] = "not an NTAG21x tag (GET_VERSION %s)" % (
            format_uid(version) if version else 'no answer')
        return res
    if version[6] == NTAG213_STORAGE_SIZE:
        res['model'] = 'NTAG213'
        res['reason'] = "NTAG213 is too small, use NTAG215 or NTAG216"
        return res
    if version[6] not in NTAG_MODELS:
        res['reason'] = "unknown NTAG size 0x%02X" % version[6]
        return res
    model, cc_size, dyn_lock_page = NTAG_MODELS[version[6]]
    res['model'] = model
    head = read_pages(reader, 0, 3)
    cc = head[12:16]
    if cc[0] != 0xE1 or (cc[1] >> 4) != 1 or cc[2] != cc_size or cc[3] != 0x00:
        res['reason'] = "capability container %s is not a writable %s one" % (
            format_uid(cc), model)
        return res
    if head[10] or head[11]:
        res['reason'] = "static lock bits are set"
        return res
    cfg = read_pages(reader, dyn_lock_page, dyn_lock_page + 1)
    if cfg[0] or cfg[1] or cfg[2]:
        res['reason'] = "dynamic lock bits are set"
        return res
    if cfg[7] <= USER_LAST_PAGE:
        res['reason'] = "password protection starts at page %d" % cfg[7]
        return res
    image = head + read_pages(reader, USER_FIRST_PAGE, USER_LAST_PAGE)
    res['empty'] = user_area_empty(image[16:])
    res['info'] = parse_tag_image(image)
    return res

def write_page(reader, channel, uid, page, data, guard):
    for attempt in range(WRITE_RETRIES):
        guard()
        if attempt:
            activate(reader, channel, uid)
        if reader.raw_write_page(page, data) != 0:
            continue
        block = reader.raw_read_pages(page)
        if block is not None and block[0:4] == list(data):
            return
    raise TagError("write of page %d failed" % page)

def write_tag(reader, channel, uid, pages, overwrite, guard, progress=None):
    """Write `pages` from page 4 on. Page 4 is blanked first and written last,
    so a write that stops part way leaves a tag that reads as empty."""
    guard()
    res = inspect(reader, channel, uid)
    if res['reason']:
        raise TagError(res['reason'])
    if not res['empty'] and not overwrite:
        raise TagError("tag already holds data, use OVERWRITE=1 to replace it")
    order = [(USER_FIRST_PAGE, BLANK_HEADER)]
    order += [(USER_FIRST_PAGE + i, pages[i]) for i in range(1, len(pages))]
    order += [(USER_FIRST_PAGE, pages[0])]
    activate(reader, channel, uid)
    for n, (page, data) in enumerate(order):
        write_page(reader, channel, uid, page, data, guard)
        if progress:
            progress(n + 1, len(order))
    last = USER_FIRST_PAGE + len(pages) - 1
    image = read_pages(reader, 0, 3) + read_pages(reader, USER_FIRST_PAGE, last)
    if image[16:] != [b for p in pages for b in p]:
        raise TagError("read-back does not match the written data")
    info = parse_tag_image(image)
    expected = parse_tag_image(image[:16] + [b for p in pages for b in p])
    if info is None or expected is None or info != expected:
        raise TagError("written tag does not parse as OpenSpool")
    return info

class FilamentTagWriter:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.reader = None
        self.print_stats = None
        self.job = None
        self.cancel_requested = False
        self.status = {'state': 'idle', 'channel': -1, 'uid': '',
                       'progress': 0, 'total': 0, 'message': ''}
        self.printer.register_event_handler('klippy:ready', self._handle_ready)
        self.gcode.register_command('FILAMENT_TAG_PEEK', self.cmd_FILAMENT_TAG_PEEK,
                                    desc=self.cmd_FILAMENT_TAG_PEEK_help)
        self.gcode.register_command('FILAMENT_TAG_WRITE', self.cmd_FILAMENT_TAG_WRITE,
                                    desc=self.cmd_FILAMENT_TAG_WRITE_help)
        self.gcode.register_command('FILAMENT_TAG_CANCEL', self.cmd_FILAMENT_TAG_CANCEL,
                                    desc=self.cmd_FILAMENT_TAG_CANCEL_help)

    def _handle_ready(self):
        self.reader = self.printer.lookup_object('fm175xx_reader', None)
        self.print_stats = self.printer.lookup_object('print_stats', None)

    def get_status(self, eventtime=None):
        return dict(self.status)

    def _print_idle(self):
        state = getattr(self.print_stats, 'state', None)
        return state in IDLE_PRINT_STATES, state

    def _guard(self):
        # Called on the reader thread before the job starts and before every page write
        if self.cancel_requested:
            raise TagError("cancelled")
        idle, state = self._print_idle()
        if not idle:
            raise TagError("printer state is %r, tags are written only when no print is running" % (state,))

    def _start(self, gcmd, func, total=0):
        if self.reader is None or not getattr(self.reader, 'enabled', True):
            raise gcmd.error("built-in RFID reader is disabled")
        if self.job is not None:
            raise gcmd.error("a tag job is already running")
        idle, state = self._print_idle()
        if not idle:
            raise gcmd.error("printer state is %r, tags are written only when no print is running" % (state,))
        channel = gcmd.get_int('CHANNEL', minval=0, maxval=3)
        self.cancel_requested = False
        try:
            self.job = self.reader.raw_job_submit(channel, func)
        except (RuntimeError, ValueError) as e:
            raise gcmd.error(str(e))
        self.status.update({'channel': channel, 'progress': 0, 'total': total,
                            'message': ''})
        return self.job

    def _wait(self, job, timeout):
        deadline = self.reactor.monotonic() + timeout
        while not job['done'].is_set():
            now = self.reactor.monotonic()
            if now > deadline:
                return False
            self.reactor.pause(now + 0.05)
        return True

    cmd_FILAMENT_TAG_PEEK_help = "Identify the tag on a channel without changing it"
    def cmd_FILAMENT_TAG_PEEK(self, gcmd):
        def job_func(reader, channel):
            self._guard()
            return inspect(reader, channel)
        self.status['uid'] = ''
        job = self._start(gcmd, job_func)
        self.status['state'] = 'peek'
        try:
            if not self._wait(job, PEEK_TIMEOUT):
                self.cancel_requested = True
                raise gcmd.error("tag peek timed out")
        finally:
            self.job = None
            if self.status['state'] == 'peek':
                self.status['state'] = 'idle'
        if job['error'] is not None:
            raise gcmd.error("channel %d: %s" % (job['channel'], job['error']))
        res = job['result']
        self.status['uid'] = format_uid(res['uid'])
        if res['info'] is not None:
            content = "OpenSpool %s" % describe(res['info'])
        elif res['empty']:
            content = "empty"
        elif res['empty'] is None:
            content = "not read"
        else:
            content = "other data"
        gcmd.respond_info("channel %d: UID=%s %s, %s, %s" % (
            job['channel'], format_uid(res['uid']), res['model'], content,
            'writable' if res['reason'] is None else 'not writable: ' + res['reason']))

    cmd_FILAMENT_TAG_WRITE_help = "Write an OpenSpool tag on a channel (NTAG215/216)"
    def cmd_FILAMENT_TAG_WRITE(self, gcmd):
        try:
            uid = parse_uid(gcmd.get('UID'))
            fields = {
                'type': gcmd.get('TYPE'),
                'color_hex': parse_color(gcmd.get('COLOR')),
                'brand': gcmd.get('BRAND', 'Generic'),
                'subtype': gcmd.get('SUBTYPE', None),
                'min_temp': gcmd.get_int('MIN_TEMP', None, minval=0, maxval=500),
                'max_temp': gcmd.get_int('MAX_TEMP', None, minval=0, maxval=500),
                'bed_min_temp': gcmd.get_int('BED_MIN_TEMP', None, minval=0, maxval=150),
                'bed_max_temp': gcmd.get_int('BED_MAX_TEMP', None, minval=0, maxval=150),
                'alpha': gcmd.get_int('ALPHA', None, minval=0, maxval=255),
                'weight': gcmd.get_int('WEIGHT', None, minval=0),
                'diameter': gcmd.get_float('DIAMETER', None, above=0.),
                'additional_color_hexes': [
                    parse_color(c) for c in gcmd.get('ADDITIONAL_COLORS', '').split(',') if c],
            }
            if len(fields['additional_color_hexes']) > 4:
                raise ValueError("at most 4 ADDITIONAL_COLORS")
            for key in ('type', 'brand', 'subtype'):
                if fields[key] is not None and not 0 < len(fields[key]) <= 32:
                    raise ValueError("%s must be 1 to 32 characters" % key.upper())
            pages = tlv_to_pages(encode_ndef_tlv(build_openspool_payload(fields)))
        except (ValueError, TagError) as e:
            raise gcmd.error(str(e))
        overwrite = gcmd.get_int('OVERWRITE', 0, minval=0, maxval=1) == 1

        def progress(done, total):
            self.status.update({'progress': done, 'total': total})

        def job_func(reader, channel):
            return write_tag(reader, channel, uid, pages, overwrite,
                             self._guard, progress)
        job = self._start(gcmd, job_func, total=len(pages) + 1)
        self.status.update({'state': 'writing', 'uid': format_uid(uid)})
        gcmd.respond_info("channel %d: writing tag %s (%d pages)"
                          % (job['channel'], format_uid(uid), len(pages) + 1))
        self.reactor.register_timer(self._check_write, self.reactor.NOW)

    def _check_write(self, eventtime):
        job = self.job
        if job is None:
            return self.reactor.NEVER
        if not job['done'].is_set():
            return eventtime + 0.2
        self.job = None
        ch = job['channel']
        if job['error'] is not None:
            state = 'cancelled' if self.cancel_requested else 'failed'
            msg = "channel %d: tag write %s: %s" % (ch, state, job['error'])
            self.status.update({'state': state, 'message': str(job['error'])})
            self.gcode.respond_raw("!! " + msg)
        else:
            msg = ("channel %d: tag %s written: %s. Run FILAMENT_DT_UPDATE CHANNEL=%d to load it"
                   % (ch, self.status['uid'], describe(job['result']), ch))
            self.status.update({'state': 'done', 'message': describe(job['result'])})
            self.gcode.respond_info(msg)
        logging.info("[filament_tag_writer] %s", msg)
        return self.reactor.NEVER

    cmd_FILAMENT_TAG_CANCEL_help = "Stop a running tag write before its next page"
    def cmd_FILAMENT_TAG_CANCEL(self, gcmd):
        if self.job is None:
            gcmd.respond_info("no tag job is running")
            return
        self.cancel_requested = True
        gcmd.respond_info("tag job cancel requested")

def load_config(config):
    return FilamentTagWriter(config)
