# Skip the heating for the purge at print start when that purge is turned off
#
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: Copyright (c) 2026 @rando-calrissian
#
# The slicer's start G-code heats the nozzle to print temperature for the purge
# and then lets it cool down before it homes Z. Without the purge that is about a
# minute for nothing. This keeps the nozzle at the idle temperature instead.
#
# Only nozzle temperatures that are in the file itself, before its first Z homing,
# are changed, and only downwards. Loading filament and flow calibration heat by
# themselves and are not affected.
import logging
import re

IDLE_TEMP = 140.        # what the start G-code uses before the purge
COOL_DELTA = 90.        # it cools down to print temperature - 90 to home Z
MAX_START = 4 * 1024 * 1024

HEAT = re.compile(r'^(\s*M10[49](?!\d)[^;]*?S)(\d+(?:\.\d+)?)', re.I)
HOME_Z = re.compile(r'^\s*G28(?!\d)(?:(?![^;]*[XY])|[^;]*Z)', re.I)
EXTRUDE = re.compile(r'^\s*G[0-3](?!\d)[^;]*E', re.I)
PURGE = re.compile(r'^\s*SM_PRINT_PREEXTRUDE_FILAMENT\b', re.I)

class PrintStartNoPurge:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.sdcard = self.stock_process = None
        self.end = 0            # file position of the first Z homing
        self.top = 0.           # highest temperature before it
        self.printer.register_event_handler("klippy:connect", self._connect)
        self.printer.register_event_handler("print_stats:start", self._start)

    def _connect(self):
        self.sdcard = self.printer.lookup_object('virtual_sdcard')
        self.stock_process = self.sdcard.process_gcode_line
        self.sdcard.process_gcode_line = self._process

    def _start(self):
        self.end = 0
        try:
            self.end, self.top = self._read_start(self.sdcard.current_file.name)
        except Exception:
            logging.exception("[print_start_no_purge] cannot read the start of the file")
        if self.end:
            logging.info("[print_start_no_purge] no purge, nozzle stays at %.0f until Z is homed",
                         IDLE_TEMP)

    def _read_start(self, path):
        top, pos, purge = 0., 0, False
        with open(path, 'rb') as f:
            for raw in f:
                line = raw.decode('utf-8', 'replace')
                if HOME_Z.match(line):
                    return (pos if purge else 0), top
                if EXTRUDE.match(line):
                    # The file extrudes by itself, it needs the heat
                    break
                purge = purge or PURGE.match(line) is not None
                heat = HEAT.match(line)
                if heat:
                    top = max(top, float(heat.group(2)))
                pos += len(raw)
                if pos > MAX_START:
                    break
        return 0, 0.

    def _process(self, line):
        if self.sdcard.file_position < self.end:
            if HOME_Z.match(line):
                self.end = 0
            heat = HEAT.match(line)
            if heat:
                temp = float(heat.group(2))
                if temp > IDLE_TEMP and temp > self.top - COOL_DELTA:
                    line = "%s%.0f%s" % (heat.group(1), IDLE_TEMP, line[heat.end():])
        return self.stock_process(line)

def load_config(config):
    return PrintStartNoPurge(config)
