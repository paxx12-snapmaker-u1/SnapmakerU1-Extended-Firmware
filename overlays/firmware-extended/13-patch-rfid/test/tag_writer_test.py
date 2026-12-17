#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @BorjaLL

# Offline test of FILAMENT_TAG_PEEK / FILAMENT_TAG_WRITE against an NTAG memory model.
#
#   python3 tag_writer_test.py
#       runs filament_tag_writer.py against a fake reader with the raw_* interface
#   python3 tag_writer_test.py --reader <patched fm175xx_reader.py>
#       also runs it through the patched reader, with its background thread,
#       answering the reader's frames (WUPA, anticollision, SELECT, READ, WRITE,
#       GET_VERSION, HALT) from the same tag model
#
# The patched reader is the stock file after all patches in ../patches; it is
# not in this repo (see `./dev.sh make extract`).

import argparse
import importlib
import os
import shutil
import sys
import tempfile
import threading
import time
import types

HERE = os.path.dirname(os.path.realpath(__file__))
EXTRAS = os.path.join(HERE, '..', 'root', 'home', 'lava', 'klipper', 'klippy', 'extras')

# Stand-in for the stock filament_protocol.py, only what the NDEF parser uses
FILAMENT_PROTOCOL_STUB = '''
FILAMENT_PROTO_OK = 0
FILAMENT_PROTO_ERR = -1
FILAMENT_PROTO_PARAMETER_ERR = -2
FILAMENT_PROTO_SIGN_CHECK_ERR = -3
FILAMENT_PROTO_COLOR_NUMS_MAX = 5
FILAMENT_INFO_STRUCT = {
    'VERSION': 0, 'VENDOR': 'NONE', 'MANUFACTURER': 'NONE', 'MAIN_TYPE': 'NONE',
    'SUB_TYPE': 'NONE', 'TRAY': 0, 'ALPHA': 0xFF, 'COLOR_NUMS': 1, 'ARGB_COLOR': 0,
    'RGB_1': 0, 'RGB_2': 0, 'RGB_3': 0, 'RGB_4': 0, 'RGB_5': 0, 'DIAMETER': 0,
    'WEIGHT': 0, 'LENGTH': 0, 'DRYING_TEMP': 0, 'DRYING_TIME': 0,
    'HOTEND_MAX_TEMP': 0, 'HOTEND_MIN_TEMP': 0, 'BED_TYPE': 0, 'BED_TEMP': 0,
    'FIRST_LAYER_TEMP': 0, 'OTHER_LAYER_TEMP': 0, 'SKU': 0, 'MF_DATE': '19700101',
    'RSA_KEY_VERSION': 0, 'OFFICIAL': False, 'CARD_UID': 0, 'CARD_TYPE': '',
}
'''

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


def section(title):
    print(f"\n=== {title} ===")


# ---------------------------------------------------------------- tag model

class Tear(Exception):
    pass


class FakeTag:
    """NTAG21x / MIFARE Classic memory and state, per NXP NTAG213/215/216 datasheet."""
    LAYOUT = {  # name: (total pages, GET_VERSION size byte, CC size byte, dynamic lock page)
        'NTAG213': (45, 0x0F, 0x12, 0x28),
        'NTAG215': (135, 0x11, 0x3E, 0x82),
        'NTAG216': (231, 0x13, 0x6D, 0xE2),
    }

    def __init__(self, uid, model='NTAG215', cc=None, static_lock=0, dyn_lock=0, auth0=0xFF):
        self.uid = list(uid)
        self.model = model
        self.state = 'idle'
        self.writes = 0
        self.tear_at = None      # write number that fails
        self.tear_commit = False  # whether the torn write still reached memory
        if model == 'MIFARE':
            self.sak = 0x08
            self.mem = bytearray(64)
            return
        self.sak = 0x00
        pages, size, cc_size, dyn = self.LAYOUT[model]
        self.version = [0x00, 0x04, 0x04, 0x02, 0x01, 0x00, size, 0x03]
        self.mem = bytearray(pages * 4)
        u = self.uid
        self.mem[0:4] = bytes([u[0], u[1], u[2], 0x88 ^ u[0] ^ u[1] ^ u[2]])
        self.mem[4:8] = bytes(u[3:7])
        self.mem[8:12] = bytes([u[3] ^ u[4] ^ u[5] ^ u[6], 0x48, static_lock, static_lock])
        self.mem[12:16] = bytes(cc if cc is not None else [0xE1, 0x10, cc_size, 0x00])
        self.mem[16:20] = bytes([0x03, 0x00, 0xFE, 0x00])
        self.mem[dyn * 4:dyn * 4 + 4] = bytes([dyn_lock, dyn_lock, dyn_lock, 0xBD])
        self.mem[dyn * 4 + 4:dyn * 4 + 8] = bytes([0x04, 0x00, 0x00, auth0])
        self.mem[dyn * 4 + 8:dyn * 4 + 12] = bytes([0x00, 0x05, 0x00, 0x00])
        self.dyn = dyn

    @property
    def pages(self):
        return len(self.mem) // 4

    def read(self, page):
        if self.model == 'MIFARE' or page >= self.pages:
            return None
        return [self.mem[((page + i) % self.pages) * 4 + j] for i in range(4) for j in range(4)]

    def write(self, page, data):
        """Returns True on ACK."""
        if self.model == 'MIFARE' or page < 2 or page >= self.pages:
            return False
        if page >= 4 and page < 16 and self.mem[10] or page >= 16 and self.mem[self.dyn * 4]:
            return False
        self.writes += 1
        if self.writes == self.tear_at:
            if self.tear_commit:
                self.mem[page * 4:page * 4 + 4] = bytes(data)
            raise Tear("tear at write %d (page %d)" % (self.writes, page))
        self.mem[page * 4:page * 4 + 4] = bytes(data)
        return True


class Air:
    """Which tags each channel's coil reaches."""
    def __init__(self):
        self.field = {0: [], 1: [], 2: [], 3: []}
        self.frames = []  # (channel, first byte, page) of READ/WRITE frames

    def tags(self, ch):
        return self.field[ch]


# ------------------------------------------------- fake reader (raw_* API)

class FakeReader:
    """The raw_* interface of the patched fm175xx_reader, on the tag model."""
    def __init__(self, air):
        self.air = air
        self.enabled = True
        self.job = None
        self.active = None
        self.ch = None
        self.callbacks = 0

    def raw_job_submit(self, channel, func):
        if self.job is not None:
            raise RuntimeError("RFID reader is busy with another tag job")
        self.job = {'channel': channel, 'func': func, 'result': None,
                    'error': None, 'done': threading.Event()}
        return self.job

    def _raw_job_poll(self):
        job = self.job
        if job is None:
            return
        self.ch = job['channel']
        try:
            job['result'] = job['func'](self, job['channel'])
        except Exception as e:
            job['error'] = e
        finally:
            self.raw_release()
            self.ch = None
            self.job = None
            job['done'].set()

    def _check(self, ch=None):
        if self.ch is None:
            raise RuntimeError("raw tag access outside a raw job")
        if ch is not None and ch not in (self.ch, self.ch ^ 1):
            raise ValueError("raw tag access to channel %d refused" % ch)

    def raw_release(self):
        for tags in self.air.field.values():
            for t in tags:
                t.state = 'idle'
        self.active = None

    def raw_activate(self, ch):
        self._check(ch)
        self.raw_release()
        tags = self.air.tags(ch)
        if not tags:
            return -24, None, None
        if len(tags) > 1:
            return -25, None, None
        self.active = (ch, tags[0])
        return 0, list(tags[0].uid), tags[0].sak

    def raw_get_version(self):
        self._check()
        tag = self.active[1]
        return None if tag.model == 'MIFARE' else list(tag.version)

    def raw_read_pages(self, page):
        self._check()
        if page < 0 or page > 0xE6:
            raise ValueError("NTAG read of page %r refused" % (page,))
        self.air.frames.append((self.active[0], 0x30, page))
        return self.active[1].read(page)

    def raw_write_page(self, page, data):
        self._check()
        if page < 4 or page > 127:
            raise ValueError("NTAG write to page %r refused" % (page,))
        self.air.frames.append((self.active[0], 0xA2, page))
        return 0 if self.active[1].write(page, data) else -30


# --------------------------------- frame-level model for the patched reader

def install_hw_stubs():
    spidev = types.ModuleType('spidev')

    class SpiDev:
        mode = 0
        max_speed_hz = 0

        def open(self, bus, dev):
            pass

        def close(self):
            pass

        def xfer2(self, data):
            return [0] * len(data)
    spidev.SpiDev = SpiDev
    gpiod = types.ModuleType('gpiod')
    gpiod.LINE_REQ_DIR_OUT = 1

    class Line:
        def request(self, **kw):
            pass

        def set_value(self, v):
            pass

        def release(self):
            pass

    class Chip:
        def __init__(self, name):
            pass

        def get_line(self, n):
            return Line()
    gpiod.Chip = Chip
    sys.modules['spidev'] = spidev
    sys.modules['gpiod'] = gpiod


class FrameTag:
    """ISO 14443-3 side of the model: answers the frames the reader sends."""
    def __init__(self, mod, air):
        self.mod = mod
        self.air = air
        self.channel = None
        self.selected = None
        self.carrier = False

    def reset_field(self):
        for tags in self.air.field.values():
            for t in tags:
                t.state = 'idle'
        self.selected = None

    def exe(self, cmd):
        m = self.mod
        ret = m.Fm175xxReturnVal()
        ret.out_param = cmd
        cmd.bytes_recved = 0
        cmd.bits_recved = 0
        send = list(cmd.send_buff[:cmd.bytes_to_send])

        def answer(data, bits=0):
            cmd.recv_buff[0:len(data)] = data
            cmd.bytes_recved = len(data)
            cmd.bits_recved = bits
            ret.err_code = m.FM175XX_OK
            return ret

        def silent():
            ret.err_code = m.FM175XX_CARD_TIMER_ERR
            return ret

        tags = self.air.tags(self.channel) if self.carrier else []
        if send[0] in (m.FM175XX_RF_CMD_WUPA, m.FM175XX_RF_CMD_REQA) and cmd.bits_to_send == 7:
            woken = [t for t in tags if t.state == 'idle'
                     or t.state == 'halt' and send[0] == m.FM175XX_RF_CMD_WUPA]
            for t in woken:
                t.state = 'ready1'
            if not woken:
                return silent()
            atqa = [0x44, 0x00] if any(len(t.uid) == 7 for t in woken) else [0x04, 0x00]
            return answer(atqa)
        level = {0x93: 0, 0x95: 1}.get(send[0])
        if level is not None and len(send) == 2 and send[1] == 0x20:
            ready = [t for t in tags if t.state == 'ready%d' % (level + 1)]
            parts = {tuple(self.cl(t, level)) for t in ready}
            if not ready:
                return silent()
            if len(parts) > 1:
                ret.err_code = m.FM175XX_CARD_COLL_ERR
                return ret
            p = list(parts.pop())
            return answer(p + [p[0] ^ p[1] ^ p[2] ^ p[3]])
        if level is not None and len(send) == 7 and send[1] == 0x70:
            for t in tags:
                if t.state == 'ready%d' % (level + 1) and self.cl(t, level) == send[2:6]:
                    if len(t.uid) == 7 and level == 0:
                        t.state = 'ready2'
                        return answer([0x04])
                    t.state = 'active'
                    self.selected = t
                    return answer([t.sak])
            return silent()
        tag = self.selected
        if send == m.FM175XX_RF_CMD_HALT:
            if tag:
                tag.state = 'halt'
                self.selected = None
            return silent()
        if tag is None or tag.state != 'active':
            return silent()
        if send[0] == 0x60 and len(send) == 1:
            if tag.model == 'MIFARE':
                tag.state = 'idle'
                return silent()
            return answer(list(tag.version))
        if send[0] == 0x30 and len(send) == 2:
            self.air.frames.append((self.channel, 0x30, send[1]))
            data = tag.read(send[1])
            if data is None:
                tag.state = 'idle'
                return answer([0x00], 4)
            return answer(data)
        if send[0] == 0xA2 and len(send) == 6:
            self.air.frames.append((self.channel, 0xA2, send[1]))
            ok = tag.write(send[1], send[2:6])
            if not ok:
                tag.state = 'idle'
            return answer([0x0A if ok else 0x00], 4)
        return silent()

    @staticmethod
    def cl(tag, level):
        if len(tag.uid) == 4:
            return tag.uid[0:4]
        return [0x88] + tag.uid[0:3] if level == 0 else tag.uid[3:7]


class FakeConfig:
    def __init__(self, printer, section='fm175xx_reader'):
        self.printer = printer
        self.section = section
        self.values = {'soc_spi_bus': 2, 'soc_spi_dev_num': 0, 'soc_spi_mode': 0,
                       'soc_spi_speed_max': 500000, 'extra_spi_bus': 2, 'extra_spi_dev_num': 1,
                       'extra_spi_mode': 0, 'extra_spi_speed_max': 500000,
                       'soc_ch_1': 3, 'soc_ch_2': 2, 'extra_ch_1': 0, 'extra_ch_2': 1}

    def get_printer(self):
        return self.printer

    def getint(self, name, default=None, **kw):
        return self.values.get(name, default)

    def getboolean(self, name, default=None):
        return default

    def getchoice(self, name, choices, default=None):
        return default


def make_patched_reader(path, pkg, air, printer):
    install_hw_stubs()
    shutil.copy(path, os.path.join(pkg.__path__[0], 'fm175xx_reader.py'))
    mod = importlib.import_module(pkg.__name__ + '.fm175xx_reader')
    cls = mod.FM175XXReader
    if not hasattr(mod, 'frames'):
        mod.time = types.SimpleNamespace(sleep=lambda s: None, time=time.time)
        orig_select = cls._FM175XXReader__select_channel
        orig_cw = cls._FM175XXReader__set_carrier_wave

        def select_channel(self, channel):
            mod.frames.channel = channel
            mod.frames.reset_field()
            orig_select(self, channel)

        def set_cw(self, mode):
            mod.frames.carrier = mode != mod.FM175XX_CW_DISABLE
            if not mod.frames.carrier:
                mod.frames.reset_field()
            orig_cw(self, mode)
        cls._FM175XXReader__select_channel = select_channel
        cls._FM175XXReader__set_carrier_wave = set_cw
        cls._FM175XXReader__command_exe = lambda self, cmd: mod.frames.exe(cmd)
    mod.frames = FrameTag(mod, air)
    reader = cls(FakeConfig(printer))
    reader.callbacks = 0

    def cb(*args):
        reader.callbacks += 1
    reader.register_cb_2_card_info_deal(cb)
    return reader


# -------------------------------------------------------- Klipper stand-ins

class CommandError(Exception):
    pass


class FakeGcmd:
    error = CommandError

    def __init__(self, params):
        self.params = {k.upper(): str(v) for k, v in params.items()}
        self.lines = []

    def get(self, name, default=Exception):
        if name in self.params:
            return self.params[name]
        if default is Exception:
            raise CommandError("missing " + name)
        return default

    def get_int(self, name, default=Exception, minval=None, maxval=None):
        v = self.get(name, default)
        if v is None:
            return None
        v = int(v)
        if minval is not None and v < minval or maxval is not None and v > maxval:
            raise CommandError("%s out of range" % name)
        return v

    def get_float(self, name, default=Exception, above=None):
        v = self.get(name, default)
        return None if v is None else float(v)

    def respond_info(self, msg):
        self.lines.append(msg)


class FakeReactor:
    NOW = 0.
    NEVER = 9.e99

    def __init__(self, threaded):
        self.threaded = threaded
        self.reader = None
        self.timers = []

    def monotonic(self):
        return time.monotonic()

    def pause(self, t):
        if self.threaded:
            time.sleep(0.01)
        else:
            self.reader._raw_job_poll()

    def register_timer(self, cb, when):
        self.timers.append(cb)


class FakePrinter:
    def __init__(self, reactor):
        self.reactor = reactor
        self.objects = {}
        self.commands = {}
        self.raw = []
        self.ready = []
        self.print_stats = types.SimpleNamespace(state='standby')
        self.objects['print_stats'] = self.print_stats
        printer = self

        class Gcode:
            def register_command(self, name, func, desc=None):
                printer.commands[name] = func

            def respond_info(self, msg):
                printer.raw.append(msg)

            def respond_raw(self, msg):
                printer.raw.append(msg)
        self.objects['gcode'] = Gcode()
        self.objects['pins'] = object()

    def get_reactor(self):
        return self.reactor

    def lookup_object(self, name, default=Exception):
        if name in self.objects:
            return self.objects[name]
        if default is Exception:
            raise KeyError(name)
        return default

    def register_event_handler(self, event, cb):
        if event == 'klippy:ready':
            self.ready.append(cb)

    def load_object(self, config, name):
        if name not in self.objects:
            mod = importlib.import_module(PKG + '.' + name)
            self.objects[name] = mod.load_config(FakeConfig(self, name))
        return self.objects[name]


PKG = 'tag_writer_extras'
RIGS = []


class Rig:
    def __init__(self, pkg, reader_path=None):
        self.air = Air()
        self.reactor = FakeReactor(threaded=reader_path is not None)
        self.printer = FakePrinter(self.reactor)
        if reader_path:
            self.reader = make_patched_reader(reader_path, pkg, self.air, self.printer)
            self.printer.objects['fm175xx_reader'] = self.reader
            RIGS.append(self)
        else:
            self.reader = FakeReader(self.air)
            self.printer.objects['fm175xx_reader'] = self.reader
            self.printer.load_object(None, 'filament_tag_writer')
        self.reactor.reader = self.reader
        for cb in self.printer.ready:
            cb()
        self.writer = self.printer.objects['filament_tag_writer']

    def stop(self):
        if self.reactor.threaded:
            self.reader._FM175XXReader__shutdown()
            RIGS.remove(self)

    def run(self, name, **params):
        """Run a G-code; returns (error or None, response lines)."""
        gcmd = FakeGcmd(params)
        self.printer.raw.clear()
        try:
            self.printer.commands[name](gcmd)
        except CommandError as e:
            return str(e), gcmd.lines
        while self.reactor.timers:
            cb = self.reactor.timers[0]
            if not self.reactor.threaded:
                self.reader._raw_job_poll()
            else:
                time.sleep(0.01)
            if cb(0.) == self.reactor.NEVER:
                self.reactor.timers.pop(0)
        return None, gcmd.lines + list(self.printer.raw)


# -------------------------------------------------------------------- tests

UID_A = [0x04, 0xA1, 0xB2, 0xC3, 0xD4, 0xE5, 0xF6]
UID_B = [0x04, 0x11, 0x22, 0x33, 0x44, 0x55, 0x66]
UID_A_HEX = '04A1B2C3D4E5F6'
WRITE = dict(CHANNEL=0, UID=UID_A_HEX, TYPE='PETG', SUBTYPE='Rapid', BRAND='Elegoo',
             COLOR='1A2B3C', ALPHA=200, MIN_TEMP=230, MAX_TEMP=260, BED_MIN_TEMP=70,
             BED_MAX_TEMP=80, ADDITIONAL_COLORS='FF0000,00FF00', WEIGHT=1000, DIAMETER=1.75)


def tag_info(mod, tag):
    return mod.parse_tag_image(list(tag.mem[0:16]) + list(tag.mem[16:128 * 4]))


def run_suite(pkg, reader_path=None):
    mod = importlib.import_module(PKG + '.filament_tag_writer')
    label = 'patched reader' if reader_path else 'fake reader'

    def rig(*tags, ch=0):
        r = Rig(pkg, reader_path)
        for t in tags:
            r.air.field[ch].append(t)
        return r

    section(f"[{label}] peek, write, read back")
    tag = FakeTag(UID_A)
    r = rig(tag)
    err, lines = r.run('FILAMENT_TAG_PEEK', CHANNEL=0)
    check("peek ok", err, None)
    check("peek reports UID, model, empty, writable",
          bool(lines) and 'UID=%s NTAG215, empty, writable' % UID_A_HEX in lines[0], True)
    err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
    check("write ok", err, None)
    check("write reports done", r.writer.get_status()['state'], 'done')
    info = tag_info(mod, tag)
    check("tag parses with filament_protocol_ndef", info is not None, True)
    if info:
        check("VENDOR", info['VENDOR'], 'Elegoo')
        check("MAIN_TYPE", info['MAIN_TYPE'], 'PETG')
        check("SUB_TYPE", info['SUB_TYPE'], 'Rapid')
        check("RGB_1", info['RGB_1'], 0x1A2B3C)
        check("ALPHA", info['ALPHA'], 200)
        check("COLOR_NUMS / RGB_2 / RGB_3", (info['COLOR_NUMS'], info['RGB_2'], info['RGB_3']),
              (3, 0xFF0000, 0x00FF00))
        check("HOTEND_MIN/MAX_TEMP", (info['HOTEND_MIN_TEMP'], info['HOTEND_MAX_TEMP']), (230, 260))
        check("BED_TEMP", info['BED_TEMP'], 70)
        check("WEIGHT / DIAMETER", (info['WEIGHT'], info['DIAMETER']), (1000, 175))
        check("CARD_UID", info['CARD_UID'], UID_A)
    check("no write outside pages 4..127",
          [p for (c, f, p) in r.air.frames if f == 0xA2 and not 4 <= p <= 127], [])
    writes = [p for (c, f, p) in r.air.frames if f == 0xA2]
    check("page 4 written first (blank) and last (header)",
          (writes[0], writes[-1], writes.count(4)), (4, 4, 2))
    check("pages 0-3 and config pages unchanged",
          (bytes(tag.mem[0:16]), bytes(tag.mem[0x82 * 4:0x86 * 4])),
          (bytes(FakeTag(UID_A).mem[0:16]), bytes(FakeTag(UID_A).mem[0x82 * 4:0x86 * 4])))
    err, lines = r.run('FILAMENT_TAG_PEEK', CHANNEL=0)
    check("peek after write shows OpenSpool content",
          bool(lines) and 'OpenSpool Elegoo PETG Rapid #1A2B3C' in lines[0], True)
    err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
    check("second write without OVERWRITE refused", err is None and r.writer.get_status()['state'], 'failed')
    check("refusal names OVERWRITE", 'OVERWRITE=1' in r.writer.get_status()['message'], True)
    w2 = dict(WRITE, TYPE='PLA', SUBTYPE='Basic', OVERWRITE=1)
    err, lines = r.run('FILAMENT_TAG_WRITE', **w2)
    check("overwrite with OVERWRITE=1", (err, r.writer.get_status()['state']), (None, 'done'))
    check("overwritten content", tag_info(mod, tag)['MAIN_TYPE'], 'PLA')
    check("card info callback calls during peek/write", r.reader.callbacks, 0)
    r.stop()

    section(f"[{label}] NTAG216 round trip")
    tag = FakeTag(UID_A, 'NTAG216')
    r = rig(tag)
    err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
    check("NTAG216 write ok", (err, r.writer.get_status()['state']), (None, 'done'))
    check("NTAG216 parses", (tag_info(mod, tag) or {}).get('MAIN_TYPE'), 'PETG')
    r.stop()

    section(f"[{label}] tear (exception) at every write")
    # The exception ends the job. Only a tear after the final page 4 write
    # reached the tag may leave content, and then it is the complete new tag.
    for commit in (False, True):
        n = 1
        parsed = []
        while True:
            tag = FakeTag(UID_A)
            tag.tear_at = n
            tag.tear_commit = commit
            r = rig(tag)
            err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
            state = r.writer.get_status()['state']
            info = tag_info(mod, tag)
            r.stop()
            if state == 'done':
                break  # no write left to tear
            check_state = state
            if info is not None:
                parsed.append((n, info['MAIN_TYPE'], info['VENDOR']))
            n += 1
        writes = n - 1
        expected = [(writes, 'PETG', 'Elegoo')] if commit else []
        check("tear %s the page reached memory, at each of %d writes: job failed (%s), tag empty%s"
              % ('after' if commit else 'before', writes, check_state,
                 ', except the complete tag after the last write' if commit else ''),
              parsed, expected)

    section(f"[{label}] write stopped at every page leaves an empty tag")
    # A print starting mid-write stops the job before the next page with no retry.
    bad = []
    total = None
    for stop_after in range(1, 200):
        tag = FakeTag(UID_A)
        r = rig(tag)
        orig = tag.write
        count = {'n': 0}

        def write(page, data, orig=orig, count=count, r=r, stop_after=stop_after):
            ok = orig(page, data)
            count['n'] += 1
            if count['n'] == stop_after:
                r.printer.print_stats.state = 'printing'
            return ok
        tag.write = write
        err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
        state = r.writer.get_status()['state']
        info = tag_info(mod, tag)
        r.stop()
        if state == 'done':
            total = stop_after
            break
        if info is not None:
            bad.append(stop_after)
    check("stopped after each of %s writes: tag parses as empty every time" % total, bad, [])

    section(f"[{label}] refusals")
    cases = [
        ("NTAG213", FakeTag(UID_A, 'NTAG213'), 'NTAG213'),
        ("MIFARE Classic", FakeTag(UID_A[:4], 'MIFARE'), 'MIFARE'),
        ("static lock bits", FakeTag(UID_A, static_lock=0x08), 'static lock'),
        ("dynamic lock bits", FakeTag(UID_A, dyn_lock=0x01), 'dynamic lock'),
        ("password from page 16", FakeTag(UID_A, auth0=0x10), 'password'),
        ("wrong CC size (NTAG216 CC on NTAG215)", FakeTag(UID_A, cc=[0xE1, 0x10, 0x6D, 0x00]), 'capability'),
        ("read-only CC", FakeTag(UID_A, cc=[0xE1, 0x10, 0x3E, 0x0F]), 'capability'),
        ("unformatted CC", FakeTag(UID_A, cc=[0, 0, 0, 0]), 'capability'),
    ]
    for desc, tag, word in cases:
        uid = format(int.from_bytes(bytes(tag.uid), 'big'), '0%dX' % (2 * len(tag.uid)))
        before = bytes(tag.mem)
        r = rig(tag)
        err, lines = r.run('FILAMENT_TAG_WRITE', **dict(WRITE, UID=uid))
        st = r.writer.get_status()
        check("%s refused" % desc, (err, st['state'], word in st['message']), (None, 'failed', True))
        check("%s unchanged" % desc, bytes(tag.mem) == before, True)
        check("%s: no WRITE frame sent" % desc, [f for f in r.air.frames if f[1] == 0xA2], [])
        r.stop()

    tag = FakeTag(UID_B)
    before = bytes(tag.mem)
    r = rig(tag)
    err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
    st = r.writer.get_status()
    check("wrong UID refused", (st['state'], 'UID changed' in st['message']), ('failed', True))
    check("wrong UID tag unchanged", bytes(tag.mem) == before, True)
    r.stop()

    for state in ('printing', 'paused', None, 'something-new'):
        tag = FakeTag(UID_A)
        r = rig(tag)
        if state is None:
            del r.printer.objects['print_stats']
            r.writer.print_stats = None
        else:
            r.printer.print_stats.state = state
        err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
        check("print state %r: write refused at entry" % state,
              err is not None and 'no print is running' in err, True)
        err, lines = r.run('FILAMENT_TAG_PEEK', CHANNEL=0)
        check("print state %r: peek refused at entry" % state, err is not None, True)
        check("print state %r: no frames sent" % state, r.air.frames, [])
        r.stop()

    tag = FakeTag(UID_A)
    r = rig(tag)
    r.air.field[1].append(tag)
    before = bytes(tag.mem)
    err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
    st = r.writer.get_status()
    check("same UID on sibling channel 1 refused", (st['state'], 'also answers on channel 1' in st['message']),
          ('failed', True))
    check("sibling case: tag unchanged", bytes(tag.mem) == before, True)
    err, lines = r.run('FILAMENT_TAG_PEEK', CHANNEL=0)
    check("sibling case: peek refused", err is not None and 'also answers' in err, True)
    r.stop()

    tag = FakeTag(UID_A)
    r = rig(tag, FakeTag(UID_B))
    err, lines = r.run('FILAMENT_TAG_WRITE', **WRITE)
    check("two tags on one channel refused", r.writer.get_status()['state'], 'failed')
    r.stop()

    r = rig()
    err, lines = r.run('FILAMENT_TAG_PEEK', CHANNEL=2)
    check("peek on empty channel: error, no tag", err is not None and 'no single tag' in err, True)
    err, lines = r.run('FILAMENT_TAG_WRITE', **dict(WRITE, CHANNEL=2))
    check("write on empty channel fails", r.writer.get_status()['state'], 'failed')
    check("card info callback calls during miss", r.reader.callbacks, 0)
    r.stop()

    section(f"[{label}] parameter checks")
    r = rig(FakeTag(UID_A))
    for desc, params in [
            ("bad UID", dict(WRITE, UID='1234')),
            ("bad COLOR", dict(WRITE, COLOR='12345')),
            ("CHANNEL 4", dict(WRITE, CHANNEL=4)),
            ("BRAND over 32 characters", dict(WRITE, BRAND='B' * 33)),
            ("5 ADDITIONAL_COLORS", dict(WRITE, ADDITIONAL_COLORS='111111,222222,333333,444444,555555')),
            ("malformed ADDITIONAL_COLORS", dict(WRITE, ADDITIONAL_COLORS='1' * 600))]:
        err, lines = r.run('FILAMENT_TAG_WRITE', **params)
        check("%s refused" % desc, err is not None, True)
    check("no frames sent for bad parameters", r.air.frames, [])
    try:
        mod.tlv_to_pages(mod.encode_ndef_tlv(b'x' * 480))
        too_long = 'accepted'
    except mod.TagError:
        too_long = 'refused'
    check("data past page 127 refused before any job", too_long, 'refused')
    r.stop()

    section(f"[{label}] page bounds at the primitive")
    r = rig(FakeTag(UID_A))
    results = {}

    def probe(reader, channel):
        reader.raw_activate(channel)
        for page in (0, 1, 2, 3, 128, 0x82, 0x83, 0x85, -1):
            try:
                reader.raw_write_page(page, [0, 0, 0, 0])
                results[page] = 'sent'
            except ValueError:
                results[page] = 'refused'
        try:
            reader.raw_activate(channel ^ 2)
            results['other chip'] = 'sent'
        except ValueError:
            results['other chip'] = 'refused'
    job = r.reader.raw_job_submit(0, probe)
    if reader_path:
        job['done'].wait(10)
    else:
        r.reader._raw_job_poll()
    check("writes to pages 0-3, 128+, lock/CFG/PWD refused",
          set(results.values()), {'refused'})
    check("no WRITE frame reached the tag", [f for f in r.air.frames if f[1] == 0xA2], [])
    try:
        r.reader.raw_write_page(10, [0, 0, 0, 0])
        outside = 'sent'
    except RuntimeError:
        outside = 'refused'
    check("raw access outside a job refused", outside, 'refused')
    r.stop()


def make_package(extras_dir):
    tmp = tempfile.mkdtemp(prefix='tag_writer_test_')
    pkg_dir = os.path.join(tmp, PKG)
    os.mkdir(pkg_dir)
    open(os.path.join(pkg_dir, '__init__.py'), 'w').close()
    for name in ('filament_protocol_ndef.py', 'filament_tag_writer.py'):
        shutil.copy(os.path.join(EXTRAS, name), pkg_dir)
    stock = os.path.join(extras_dir, 'filament_protocol.py') if extras_dir else None
    if stock and os.path.exists(stock):
        shutil.copy(stock, pkg_dir)
    else:
        with open(os.path.join(pkg_dir, 'filament_protocol.py'), 'w') as f:
            f.write(FILAMENT_PROTOCOL_STUB)
    sys.path.insert(0, tmp)
    return importlib.import_module(PKG), tmp


def main():
    parser = argparse.ArgumentParser(prog="tag_writer_test.py")
    parser.add_argument('--reader', help="patched fm175xx_reader.py to test through")
    parser.add_argument('--extras', help="extracted klippy/extras dir with the stock filament_protocol.py")
    args = parser.parse_args()
    import logging
    logging.disable(logging.CRITICAL)

    pkg, tmp = make_package(args.extras)
    try:
        run_suite(pkg)
        if args.reader:
            run_suite(pkg, args.reader)
    finally:
        for r in list(RIGS):
            r.stop()
        shutil.rmtree(tmp, ignore_errors=True)

    print(f"\n{'OK' if _failures == 0 else 'FAILED'}  {_passes} passed, {_failures} failed")
    sys.exit(0 if _failures == 0 else 1)


if __name__ == "__main__":
    main()
