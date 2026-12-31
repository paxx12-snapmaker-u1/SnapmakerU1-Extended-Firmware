#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @paxx12
"""Continue a print on a backup toolhead when a spool gets stuck or runs out.

Watches Moonraker and starts the stock auto-refill
(INNER_AUTO_REPLENISH_FILAMENT). The stock firmware picks the first toolhead
with the same filament description, so to reach another colour or brand the
stopped toolhead gets the description of the chosen one while the switch runs.
"""
import json
import logging
import os
import signal
import subprocess
import sys
import time
import urllib.error
import urllib.request

MOONRAKER = os.environ.get("MOONRAKER_URL", "http://127.0.0.1:7125")
PICKER = os.environ.get("BACKUP_TOOLHEAD_PICKER", "/usr/local/bin/backup-toolhead-picker.py")
# On persistent storage: the changed description would otherwise survive a power cut
RESTORE_FILE = os.environ.get("BACKUP_TOOLHEAD_RESTORE", "/oem/printer_data/config/extended/.backup-toolhead.json")
POLL = float(os.environ.get("BACKUP_TOOLHEAD_POLL", "1"))

TOOLS = range(4)
OBJECTS = ("print_stats", "pause_resume", "machine_state_manager", "toolhead=extruder",
           "print_task_config", "extruder", "extruder1", "extruder2", "extruder3")
SAME_KEYS = ("filament_vendor", "filament_type", "filament_sub_type")
INFO_KEYS = SAME_KEYS + ("filament_soft", "filament_color_rgba", "filament_color_multi")
FILAMENT_ERROR = 523
RUNOUT, TANGLED = 0, 38
BY_HAND = "changed by hand"
RUNOUT_GRACE = 6  # seconds the stock auto-refill gets to act first
PAUSE_PICK_TIME = 20


def query():
    url = MOONRAKER + "/printer/objects/query?" + "&".join(OBJECTS)
    with urllib.request.urlopen(url, timeout=8) as reply:
        return json.load(reply)["result"]["status"]


def gcode(script, timeout=900):
    logging.info("> %s", script)
    request = urllib.request.Request(MOONRAKER + "/printer/gcode/script",
                                     json.dumps({"script": script}).encode(),
                                     {"Content-Type": "application/json"})
    try:
        urllib.request.urlopen(request, timeout=timeout).read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(e.read().decode("utf-8", "replace")[:300])


def active_tool(status):
    return int(status["toolhead"]["extruder"][len("extruder"):] or 0)


def exception(status):
    return status["print_stats"].get("exception") or {}


def idle(status):
    return str(status["machine_state_manager"]["action_code"]) in ("0", "IDLE")


def pause_done(status):
    return status["print_stats"]["state"] == "paused" and status["pause_resume"]["is_paused"] and idle(status)


def nozzle(status, tool):
    return status["extruder%s" % (tool or "")].get("nozzle_diameter")


def described(config, tool):
    return config["filament_vendor"][tool] not in ("", "NONE", None)


def stock_match(status, tool, ignore_color=None):
    """The toolhead the stock auto-refill would pick, or None."""
    config = status["print_task_config"]
    if not described(config, tool):
        return None
    if ignore_color is None:
        ignore_color = config.get("replenish_ignore_color")
    colors = config["filament_color_multi"]
    matches = [t for t in TOOLS if t != tool and config["filament_exist"][t]
               and nozzle(status, t) == nozzle(status, tool)
               and all(config[k][t] == config[k][tool] for k in SAME_KEYS)]
    for t in matches:
        if colors[t] == colors[tool]:
            return t
    if not matches or not ignore_color:
        return None

    def distance(t):
        a, b = ([int(colors[x]["colors"][0][i:i + 2], 16) for i in (0, 2, 4)] for x in (t, tool))
        return sum((w * (p - q)) ** 2 for w, p, q in zip((0.299, 0.587, 0.114), a, b))
    return min(matches, key=distance)


def can_replace(status, tool, other):
    """The user may pick another colour or brand, but not another filament type or nozzle."""
    config = status["print_task_config"]

    def usable(value):
        return value and not any(c in value for c in '"\\;\n')
    return (other != tool and config["filament_exist"][other]
            and described(config, tool) and described(config, other)
            and all(usable(config[k][t]) for k in SAME_KEYS for t in (tool, other))
            and config["filament_type"][other] == config["filament_type"][tool]
            and config["filament_soft"][other] == config["filament_soft"][tool]
            and nozzle(status, other) == nozzle(status, tool))


def describe(config, tool, source, shift_color=False):
    """G-code that gives `tool` the filament description of `source`."""
    multi = config["filament_color_multi"][source]
    colors = list(multi["colors"])
    if shift_color:
        colors[0] = colors[0][:5] + "%X" % (int(colors[0][5], 16) ^ 1)
    command = ('SET_PRINT_FILAMENT_CONFIG CONFIG_EXTRUDER=%d VENDOR="%s" FILAMENT_TYPE="%s" FILAMENT_SUBTYPE="%s" '
               'SOFT=%d COLOR_NUMS=%d COLORS=%s MULTI_MODE=%d ALPHA=%d FORCE=1' % (
                   tool, config["filament_vendor"][source], config["filament_type"][source],
                   config["filament_sub_type"][source], config["filament_soft"][source], len(colors),
                   ",".join(colors), multi.get("mode", 0), multi.get("alpha", 255)))
    if "filament_spool_id" in config:
        command += " FILAMENT_SPOOL_ID=%d" % (config["filament_spool_id"][tool] or 0)
    return command


def set_sensor(tool, enabled):
    gcode("SET_FILAMENT_SENSOR SENSOR=e%d_filament ENABLE=%d SAVE=0" % (tool, enabled), 60)


def restore():
    """Undo the temporary changes of an earlier switch."""
    if not os.path.exists(RESTORE_FILE):
        return
    with open(RESTORE_FILE) as f:
        saved = json.load(f)
    set_sensor(saved["tool"], 1)
    for command in saved["commands"]:
        gcode(command, 60)
    os.remove(RESTORE_FILE)


class BackupToolhead:
    def __init__(self, use_screen):
        self.use_screen = use_screen
        self.backups = [None] * 4  # chosen on the screen for this print
        self.known = {}  # filament descriptions, the firmware clears the one that ran out
        self.failed = set()  # toolheads that stopped during this print
        self.picker = None
        self.switching = self.quit = self.test = False

    # Screen

    def pick(self, mode, status, rows, seconds):
        """Show the picker. Returns its choices per toolhead, "pause", or None if it did not run."""
        colors = [c["colors"][0][:6] for c in status["print_task_config"]["filament_color_multi"]]
        request = {"mode": mode, "colors": colors, "rows": rows, "seconds": seconds}
        self.picker = subprocess.Popen([sys.executable, PICKER], stdin=subprocess.PIPE,
                                       stdout=subprocess.PIPE, text=True)
        try:
            output = self.picker.communicate(json.dumps(request))[0]
        finally:
            code, self.picker = self.picker.returncode, None
            if code != 0:  # it may have died while the stock GUI was stopped
                subprocess.run(["killall", "-CONT", "gui"], stderr=subprocess.DEVNULL)
        if code != 0:
            logging.info("the picker did not run (exit code %s)", code)
            return None
        return json.loads(output)

    def show_switch(self, status, tool, target, by_hand):
        """Show the change on the screen while it runs. The switch does not depend on it."""
        if not self.use_screen:
            return
        colors = [c["colors"][0][:6] for c in status["print_task_config"]["filament_color_multi"]]
        rows = [{"tool": tool, "options": [target], "selected": None}]
        request = {"mode": "manual" if by_hand else "switch", "colors": colors, "rows": rows, "seconds": 180}
        try:
            self.picker = subprocess.Popen([sys.executable, PICKER], stdin=subprocess.PIPE,
                                           stdout=subprocess.DEVNULL, text=True)
            json.dump(request, self.picker.stdin)
            self.picker.stdin.close()
        except OSError as e:
            logging.info("the switch is not shown: %s", e)

    def hide_switch(self):
        picker, self.picker = self.picker, None
        if picker is None:
            return
        picker.terminate()
        try:
            picker.wait(10)
        except subprocess.TimeoutExpired:
            picker.kill()
            picker.wait()
        subprocess.run(["killall", "-CONT", "gui"], stderr=subprocess.DEVNULL)

    def pick_one(self, mode, status, tool, seconds):
        options = [t for t in TOOLS if t not in self.failed and can_replace(status, tool, t)]
        if not self.use_screen or not options:
            return None
        choice = self.pick(mode, status, [{"tool": tool, "options": options, "selected": None}], seconds)
        return choice[tool] if isinstance(choice, list) else choice

    def print_started(self):
        """Ask which toolhead takes over which. The print does not wait for the answer."""
        self.backups = [None] * 4
        if not self.use_screen:
            return
        for _ in range(15):  # the toolheads in use are filled in shortly after the start
            status = query()
            config = status["print_task_config"]
            if any(config["extruders_used"][:4]) or status["print_stats"]["state"] != "printing":
                break
            time.sleep(0.2)
        if status["print_stats"]["state"] != "printing" or not config.get("auto_replenish_filament"):
            return
        rows = []
        for tool in TOOLS:
            if not config["extruders_used"][tool] or stock_match(status, tool, False) is not None:
                continue  # unused, or an identical spool is loaded
            options = [t for t in TOOLS if can_replace(status, tool, t)]
            if options:
                rows.append({"tool": tool, "options": options, "selected": stock_match(status, tool)})
        if not rows:
            return
        choices = self.pick("start", status, rows, 60)
        if isinstance(choices, list):
            self.backups = choices
            logging.info("backups chosen: %s", self.names(choices))

    @staticmethod
    def names(choices):
        return ", ".join("%d -> %d" % (t + 1, c + 1) for t, c in enumerate(choices) if c is not None) or "none"

    # Switching

    def fill_in(self, status, tool):
        """Use the remembered description of a spool that ran out. Returns the real one."""
        actual = status.setdefault("actual_config", status["print_task_config"])
        if not described(actual, tool) and tool in self.known:
            config = dict(actual)
            for key in INFO_KEYS:
                config[key] = list(config[key])
                config[key][tool] = self.known[tool][key]
            status["print_task_config"] = config
        return actual

    def stopped(self, status, tool, reason):
        """A spool got stuck or ran out: pick the backup and switch to it."""
        self.fill_in(status, tool)
        self.failed.add(tool)
        if not status["print_task_config"].get("auto_replenish_filament"):
            logging.info("toolhead %d %s, auto-refill is off, staying paused", tool + 1, reason)
            return
        target = self.backups[tool]
        if target is None or target in self.failed or not can_replace(status, tool, target):
            target = stock_match(status, tool)
        if target is None or target in self.failed:
            target = self.pick_one("stopped", status, tool, 600)
            status = query()  # the question may have taken a while
            self.fill_in(status, tool)
            if self.quit or not pause_done(status):
                return
            if target not in TOOLS or not can_replace(status, tool, target):
                logging.info("toolhead %d %s, no backup, staying paused", tool + 1, reason)
                return
        self.switch(status, tool, target, reason)

    def paused_by_user(self, status, tool):
        """Offer the other toolheads for a while. Without a tap it stays a normal pause."""
        if not status["print_task_config"].get("auto_replenish_filament"):
            return
        target = self.pick_one("paused", status, tool, PAUSE_PICK_TIME)
        status = query()
        if (self.quit or target not in TOOLS or not pause_done(status) or exception(status).get("id")
                or active_tool(status) != tool or not can_replace(status, tool, target)):
            return
        if self.switch(status, tool, target, BY_HAND):
            backup = self.backups[tool]
            if self.backups[target] is None and backup != target:
                self.backups[target] = backup  # the new toolhead inherits the backup

    def switch(self, status, tool, target, reason):
        logging.info("toolhead %d %s, switching to %d", tool + 1, reason, target + 1)
        actual = self.fill_in(status, tool)
        config = status["print_task_config"]
        commands, undo = [], []
        if target != stock_match(status, tool):
            keys = SAME_KEYS + ("filament_color_multi",)
            # The firmware takes the first match, so tell lower-numbered twins of the target apart
            twins = [t for t in range(target) if t != tool and all(config[k][t] == config[k][target] for k in keys)]
            commands = [describe(config, tool, target)] + [describe(config, t, t, True) for t in twins]
            undo = [describe(actual, t, t) for t in [tool] + twins]
        self.switching = True
        try:
            with open(RESTORE_FILE, "w") as f:
                json.dump({"tool": tool, "commands": undo}, f)
                f.flush()
                os.fsync(f.fileno())
            self.show_switch(status, tool, target, reason == BY_HAND)
            for command in commands:
                gcode(command, 60)
            set_sensor(tool, 0)  # otherwise the firmware resumes on the same toolhead
            gcode("INNER_AUTO_REPLENISH_FILAMENT EXTRUDER=%d" % tool)
        except Exception as e:
            logging.error("switch failed: %s", e)
        finally:
            self.hide_switch()
            for _ in range(5):
                try:
                    restore()
                    break
                except Exception as e:
                    logging.error("restore failed, trying again: %s", e)
                    time.sleep(3 * POLL)
            self.switching = False
        status = query()
        done = status["print_stats"]["state"] == "printing" and active_tool(status) == target
        logging.info("printing with toolhead %d" % (target + 1) if done else "no switch, the print is paused")
        return done

    def test_blockage(self, status):
        """Pause and continue as after a tangle, without touching a spool."""
        tool = active_tool(status)
        logging.info("test: toolhead %d is treated as stuck", tool + 1)
        gcode("PAUSE", 180)
        for _ in range(120):
            status = query()
            if pause_done(status):
                self.stopped(status, tool, "stuck (test)")
                return
            time.sleep(POLL)

    # Main loop

    def run(self):
        ready = False  # seen idle, so the next print starts while we watch
        watching = False
        runout_since = None
        offline = False
        while not self.quit:
            try:
                status = query()
                offline = False
                state = status["print_stats"]["state"]
                if state != "paused":
                    runout_since = None
                    if os.path.exists(RESTORE_FILE):
                        restore()
                if state == "printing":
                    config = status["print_task_config"]
                    for t in TOOLS:
                        if described(config, t):
                            self.known[t] = {k: config[k][t] for k in INFO_KEYS}
                    if not watching:
                        watching = True
                        if ready:
                            self.print_started()
                        ready = False
                    elif self.test and idle(status):
                        self.test = watching = False
                        self.test_blockage(status)
                elif state != "paused":
                    ready, watching, self.test = True, False, False
                    self.failed.clear()
                elif watching and pause_done(status):
                    tool, error = active_tool(status), exception(status)
                    if not error.get("id"):
                        watching = False
                        self.paused_by_user(status, tool)
                    elif error["id"] != FILAMENT_ERROR or error.get("index") != tool \
                            or error.get("code") not in (RUNOUT, TANGLED):
                        watching = False
                    else:
                        runout_since = runout_since or time.monotonic()
                        if error["code"] == TANGLED or time.monotonic() - runout_since >= RUNOUT_GRACE * POLL:
                            watching, runout_since = False, None
                            self.stopped(status, tool, "ran out" if error["code"] == RUNOUT else "is stuck")
            except Exception as e:
                if not offline:
                    logging.warning("%s", str(e)[:200])
                offline = True
            time.sleep(5 * POLL if offline else POLL)

    def stop(self, *_):
        self.quit = True
        if self.picker:
            self.picker.terminate()
        if not self.switching:
            sys.exit(0)

    def request_test(self, *_):
        self.test = True


def main():
    logging.basicConfig(level=logging.INFO, stream=sys.stdout, format="%(asctime)s %(message)s")
    service = BackupToolhead(use_screen=sys.argv[1:] == ["screen"])
    signal.signal(signal.SIGTERM, service.stop)
    signal.signal(signal.SIGUSR1, service.request_test)
    logging.info("started, screen picker %s", "on" if service.use_screen else "off")
    service.run()


if __name__ == "__main__":
    main()
