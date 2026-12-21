#!/usr/bin/env python3
# Generates second_row_tools.cfg: 1 to 4 second-row heads (H4-H7) as Klipper tools T4-T7 (extruder4-7), with tool
# changes that move the row with the lift. With --rack-lift it also writes the lift config rack_lift.cfg.
# Everything that belongs to one printer (chip ids, holder positions, pins, lift travel) comes from a settings
# file; second_row.example.cfg lists every key. Only the Python 3 standard library, so it also runs on the printer
# (second-row-config in the firmware image). Needs the included klippy patch.
# Usage: python3 -I make_second_row_tools_cfg.py [--settings=FILE] [--level=1-4] [--firmware=VERSION |
#        --head-fw=BUILD | --head-fw-file=FILE] [--rack-lift=OUT] [--all-switches] [--all-locks] second_row_tools.cfg
import configparser, os, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
# The heads (index, chip id, holder position, idle Y), from the settings file's [head 4] ... [head 7] sections
TOOLS = []
# Head firmware build, part of the by-id name. It changes when the heads are re-flashed after a printer
# firmware update: Klipper then cannot find the heads until it matches.
HEAD_FW = '20261130204510-d41714fe05'
# Bed drop for a second-row change, from wherever the bed is: the lowered row hangs this far below the nozzle
# plane (the prototype's dock moves needed bed Z 10.102 with an empty bed), so a printed part's top clears it
BED_DROP = 10.102
# mm/s of the bed drop and its restore (the printer's max_z_velocity)
BED_SPEED = 30
# Extra distance in front of the row heads' idle Y before the row moves: at the idle Y a head on the carriage was
# hit by a neighbouring row head swinging down (prime tower X 84.4, 2026-12-06)
FRONT_CLEARANCE = 15
# The heads' configured idle Y (y_idle_position) is ROW2_FRONT_Y, not their own idle Y above: the firmware pick
# and park end there, so the carriage doesn't stop at the idle Y and then move on to the band edge
# mm/s of the carriage move out of the row band (the T0-T3 fast_move_speed). Together with the bed drop, the Z
# speed limit caps the combined move.
FRONT_SPEED = 550
# Lift, measured 2026-12-05 with the D12 drum: RACK_TEST_JOG TURNS=-2.7 SPEED=3 lifts the row from its lower
# rest to the up position (negative = up). Speeds in motor turns/s, accelerations in turns/s^2.
# At 6 turns/s^2 the 2.7-turn move just reaches 4 turns/s (about 1.35 s).
UP_TURNS = -2.7
RAISE_SPEED = 4
LOWER_SPEED = 4
RAISE_ACCEL = 6
LOWER_ACCEL = 6
# Wait after a lift move before anything else moves. Lowering: the row comes to rest before the carriage docks.
# Raising: the motor holds the row clear of everything, so no wait.
RAISE_SETTLE_MS = 0
LOWER_SETTLE_MS = 150
# The bed and the carriage move while the row swings. Lowering: the row starts down, and the carriage leaves the
# row band while the bed drops, in one move; the heads come below Z 120 only in the second half of the 90 degree
# swing and reach the nozzle plane in its last few degrees. Raising: the carriage leaves the band first (the heads swing forward
# through it right away), and the bed starts back up after this fraction of the raise time; the swing lifts the
# heads clear of the nozzle plane in its first ~10 degrees.
RESTORE_AT = 0.5
# Switches on the lift Pico, each enabled on its own: its pin ('lift:gpioN') once it is
# fitted, None until then, so a partly wired row works. --all-switches uses the planned pins (PLANNED_SWITCHES).
# Row down: NC microswitch at the lower stops, COM to GND, NC to the pin (internal pull-up); pressed (open) = row
# seated. Row up: the same at the raised stop; pressed = row up. A broken wire reads as pressed, so the next move
# that should release that switch stops with both switches pressed.
ROW_DOWN_SWITCH = None
ROW_UP_SWITCH = None
# Park switches in the heads' holders on the lifter arms, {tool: pin}: NO microswitch, COM to GND, NO to the pin
# (internal pull-up); closed = head seated. Heads without one keep the interim sensor (PARK_HALL).
PARK_SWITCHES = {}
# Planned pins (tools/wiring), each can be changed in the settings file: the row switches, and a park switch per head.
# Head 7 has no planned pin: with every wiring option fitted all of Pico A's GPIOs are in use, so its [head 7]
# section has to name one.
ROW_DOWN_PIN = 'lift:gpio7'
ROW_UP_PIN = 'lift:gpio6'
PARK_PINS = {4: 'lift:gpio0', 5: 'lift:gpio1', 6: 'lift:gpio17'}
# Row-up switch opening while the row is held up (a drop): 'shutdown' = emergency stop (the lift keeps holding),
# 'report' = an error line only, for setting the switch up
ROW_DROP_ACTION = 'shutdown'
# ms after a lift move has ended before the row switches are read
SWITCH_SETTLE_MS = 20
# Row-lock servos on the lift Pico (SG90s on the 6 V servo rail, tools/wiring: upper GP28, lower GP22), each
# enabled on its own like the switches: its pin once fitted, None until then. --all-locks uses the planned pins.
# The upper lock holds the raised row, the lower lock holds it on its lower stops. Before every lift move both open;
# after it, the lock for the new position closes. The lower lock needs rack_lift.cfg's dummy enable_pin off gpio22.
UPPER_LOCK_SERVO = None
LOWER_LOCK_SERVO = None
UPPER_LOCK_PIN = 'lift:gpio28'
LOWER_LOCK_PIN = 'lift:gpio22'
# Servo angles in degrees: *_OPEN is the open position, locked = open + stroke. The upper lock moves about 10
# degrees, the lower one about 20, both "up" to lock. Which way "up" is in servo degrees depends on how the servo
# is mounted: if a lock moves the wrong way, flip its stroke's sign. The open angles are a mid-range start: set them
# on the bench with SR_LOCK LOCK=upper|lower ANGLE=<deg> before fitting the horns.
UPPER_LOCK_OPEN = 90
UPPER_LOCK_STROKE = 10
LOWER_LOCK_OPEN = 90
LOWER_LOCK_STROKE = 20
# ms a lock servo gets for its move before the next servo or the lift moves. One servo moves at a time: the servo
# buck is sized for one SG90 at stall (tools/wiring). An SG90 turns 60 degrees in about 0.1 s.
LOCK_MOVE_MS = 300
# SG90 pulse widths (s) for 0 and 180 degrees
SERVO_MIN_PULSE = 0.0005
SERVO_MAX_PULSE = 0.0025

USAGE = ('usage: make_second_row_tools_cfg.py [--settings=FILE] [--level=1-4] [--firmware=VERSION | --head-fw=BUILD |\n'
         '       --head-fw-file=FILE] [--rack-lift=OUT] [--all-switches] [--all-locks] second_row_tools.cfg')
args = [a for a in sys.argv[1:] if not a.startswith('--')]
opts = dict(a[2:].split('=', 1) for a in sys.argv[1:] if a.startswith('--') and '=' in a)
flags = [a for a in sys.argv[1:] if a.startswith('--') and '=' not in a]
unknown = [a for a in list(opts) + [f[2:] for f in flags] if a not in (
    'settings', 'level', 'firmware', 'head-fw', 'head-fw-file', 'rack-lift', 'rack-lift-template', 'all-switches',
    'all-locks')]
if len(args) != 1 or unknown:
    sys.exit(USAGE + ('\nunknown option: --%s' % unknown[0] if unknown else ''))
SETTINGS = opts.get('settings', os.path.join(HERE, 'second_row.example.cfg'))


def fail(msg):
    sys.exit('%s: %s' % (SETTINGS, msg))


# Settings file (second_row.example.cfg shows every key). [second_row] keys that change the defaults above:
TUNABLE = {
    'bed_drop': 'BED_DROP', 'bed_speed': 'BED_SPEED', 'front_clearance': 'FRONT_CLEARANCE',
    'front_speed': 'FRONT_SPEED', 'up_turns': 'UP_TURNS', 'raise_speed': 'RAISE_SPEED', 'lower_speed': 'LOWER_SPEED',
    'raise_accel': 'RAISE_ACCEL', 'lower_accel': 'LOWER_ACCEL', 'raise_settle_ms': 'RAISE_SETTLE_MS',
    'lower_settle_ms': 'LOWER_SETTLE_MS', 'restore_at': 'RESTORE_AT', 'switch_settle_ms': 'SWITCH_SETTLE_MS',
    'row_drop_action': 'ROW_DROP_ACTION', 'row_down_pin': 'ROW_DOWN_PIN', 'row_up_pin': 'ROW_UP_PIN',
    'upper_lock_pin': 'UPPER_LOCK_PIN', 'lower_lock_pin': 'LOWER_LOCK_PIN', 'upper_lock_open': 'UPPER_LOCK_OPEN',
    'upper_lock_stroke': 'UPPER_LOCK_STROKE', 'lower_lock_open': 'LOWER_LOCK_OPEN',
    'lower_lock_stroke': 'LOWER_LOCK_STROKE', 'lock_move_ms': 'LOCK_MOVE_MS', 'servo_min_pulse': 'SERVO_MIN_PULSE',
    'servo_max_pulse': 'SERVO_MAX_PULSE',
}
cfg = configparser.ConfigParser(inline_comment_prefixes=('#', ';'), interpolation=None)
try:
    if not cfg.read(SETTINGS):
        fail('not found')
except configparser.Error as e:
    fail(str(e).replace('\n', ' '))
if not cfg.has_section('second_row'):
    fail('no [second_row] section')
row = cfg['second_row']
for key, value in row.items():
    if key in ('level', 'lift_chip_id'):
        continue
    if key not in TUNABLE:
        fail('unknown key %r in [second_row]' % key)
    name = TUNABLE[key]
    old = globals()[name]
    if isinstance(old, str):
        globals()[name] = value.strip()
        continue
    try:
        num = float(value)
    except ValueError:
        fail('%s must be a number, got %r' % (key, value))
    globals()[name] = int(num) if isinstance(old, int) and num == int(num) else num
LIFT_CHIP_ID = row.get('lift_chip_id', '').strip() or 'REPLACE_WITH_LIFT_PICO_CHIP_ID'
if [s for s in cfg.sections() if s != 'second_row' and not re.fullmatch(r'head \d+', s)]:
    fail('the sections are [second_row] and [head 4] ... [head 7]')
heads = sorted(int(s.split()[1]) for s in cfg.sections() if s != 'second_row')
if not heads or heads != list(range(4, 4 + len(heads))) or len(heads) > 4:
    fail('give 1 to 4 heads as [head 4] ... [head 7], numbered from 4 without gaps')
for n in heads:
    s = cfg['head %d' % n]
    unknown = [k for k in s if k not in ('chip_id', 'park_position', 'idle_y', 'park_switch')]
    if unknown:
        fail('unknown key %r in [head %d]' % (unknown[0], n))
    park = re.sub(r'\s', '', s.get('park_position', ''))
    if not re.fullmatch(r'-?\d+(\.\d+)?,-?\d+(\.\d+)?', park):
        fail('[head %d] park_position must be X,Y (the xy_park_position of its holder)' % n)
    try:
        idle_y = float(s.get('idle_y', ''))
    except ValueError:
        fail('[head %d] idle_y must be a number' % n)
    TOOLS.append((n, s.get('chip_id', '').strip() or 'REPLACE_WITH_H%d_CHIP_ID' % n, park, idle_y))
    if 'park_switch' in s:
        PARK_PINS[n] = s['park_switch'].strip()
PARK_PINS = {n: PARK_PINS[n] for n in heads if PARK_PINS.get(n)}
ROW2_IDLE_Y = min(t[3] for t in TOOLS)
ROW2_FRONT_Y = ROW2_IDLE_Y - FRONT_CLEARANCE
LAST = heads[-1]

if '--all-switches' in flags:
    ROW_DOWN_SWITCH, ROW_UP_SWITCH, PARK_SWITCHES = ROW_DOWN_PIN, ROW_UP_PIN, dict(PARK_PINS)
if '--all-locks' in flags:
    UPPER_LOCK_SERVO, LOWER_LOCK_SERVO = UPPER_LOCK_PIN, LOWER_LOCK_PIN
# --firmware=<version>: the head firmware build of that printer firmware, for the heads' by-id names. It is the
# printer's /home/lava/firmware_MCU/VERSION (--head-fw-file on the printer), and becomes the heads' once they are
# re-flashed with it.
HEAD_FW_BY_FIRMWARE = {
    '2.0.0-phase-2b2aa9c': '20261130204510-d41714fe05',
    '2.2.0-paxx12-develop-7a94b56': '20261207143731-107748fea9',
    '2.2.0-paxx12-develop-5f58921': '20261207143731-107748fea9',
}
# --level=N (or level: N in the settings): the wiring levels of tools/wiring, each adding to the one before. Sets
# every switch and lock setting.
HEADS_H = 'H4' if LAST == 4 else 'H4-H%d' % LAST
LEVELS = {
    1: ('lift', 'lift and heads only, park detection from the heads\' Hall sensors'),
    2: ('row-switches', '+ row-down and row-up switches'),
    3: ('park-switches', '+ %s park switches' % HEADS_H),
    4: ('base', '+ upper and lower row-lock servos (the Base build of tools/wiring)'),
}
build_lines = []
if 'firmware' in opts:
    if opts['firmware'] not in HEAD_FW_BY_FIRMWARE:
        sys.exit('--firmware must be one of %s' % ', '.join(HEAD_FW_BY_FIRMWARE))
    HEAD_FW = HEAD_FW_BY_FIRMWARE[opts['firmware']]
    build_lines.append('Firmware: %s (head firmware %s).' % (opts['firmware'], HEAD_FW))
elif 'head-fw-file' in opts:
    try:
        HEAD_FW = open(opts['head-fw-file']).readline().strip()
    except OSError as e:
        sys.exit('--head-fw-file: %s' % e)
    build_lines.append('Head firmware %s (from %s).' % (HEAD_FW, opts['head-fw-file']))
elif 'head-fw' in opts:
    HEAD_FW = opts['head-fw'].strip()
    build_lines.append('Head firmware %s.' % HEAD_FW)
if not re.fullmatch(r'[0-9A-Za-z._-]+', HEAD_FW):
    sys.exit('head firmware build %r is not a by-id name part' % HEAD_FW)
level = opts.get('level', row.get('level', '0')).strip()
if not level.isdigit() or int(level) > 4 or ('level' in opts and int(level) == 0):
    sys.exit('level must be 1-4 (--level), or 0-4 in the settings (0: switches and locks as the flags give them)')
level = int(level)
if level:
    ROW_DOWN_SWITCH, ROW_UP_SWITCH = (ROW_DOWN_PIN, ROW_UP_PIN) if level >= 2 else (None, None)
    PARK_SWITCHES = dict(PARK_PINS) if level >= 3 else {}
    UPPER_LOCK_SERVO, LOWER_LOCK_SERVO = (UPPER_LOCK_PIN, LOWER_LOCK_PIN) if level >= 4 else (None, None)
    build_lines.insert(0, 'Build: level %d (%s), %s.' % ((level,) + LEVELS[level]))
build_lines.insert(0, 'Heads: %s, from %s.' % (', '.join('H%d' % n for n in heads), os.path.basename(SETTINGS)))
LOCKS = [(name, pin, open_angle, open_angle + stroke) for name, pin, open_angle, stroke in (
    ('upper', UPPER_LOCK_SERVO, UPPER_LOCK_OPEN, UPPER_LOCK_STROKE),
    ('lower', LOWER_LOCK_SERVO, LOWER_LOCK_OPEN, LOWER_LOCK_STROKE)) if pin]
if ROW_DROP_ACTION not in ('shutdown', 'report'):
    fail('row_drop_action must be shutdown or report')
if any(not 0 <= a <= 180 for _, _, o, l in LOCKS for a in (o, l)):
    fail('lock angles (open, open + stroke) must be 0-180')
# Every pin once: the switches and servos in use, and rack_lift.cfg's own lift pins
used = [('row-down switch', ROW_DOWN_SWITCH), ('row-up switch', ROW_UP_SWITCH)]
used += [('H%d park switch' % n, p) for n, p in sorted(PARK_SWITCHES.items())]
used += [('%s lock servo' % name, pin) for name, pin, _, _ in LOCKS]
used += [('rack_lift.cfg', 'lift:gpio%d' % g) for g in (2, 3, 4, 5, 25)]
seen = {}
for what, pin in used:
    if not pin:
        continue
    if not re.fullmatch(r'\w+:\w+', pin):
        fail('%s pin %r must look like lift:gpio7' % (what, pin))
    if pin in seen:
        fail('%s and %s both use %s' % (seen[pin], what, pin))
    seen[pin] = what
# Names in the texts
N_TOOLS = 4 + len(TOOLS)
ROW2_T = 'T4' if LAST == 4 else 'T4-T%d' % LAST
ROW2_E = 'e4' if LAST == 4 else 'e4-e%d' % LAST
ROW2_X = 'extruder4' if LAST == 4 else 'extruder4-%d' % LAST
ROW2_NUMS = '|'.join(str(n) for n in heads)
ROW2_RANGE = '4' if LAST == 4 else '4-%d' % LAST
# Default tool cycle: the rows alternate, so every change also moves the row
CYCLE = ','.join(str(t) for pair in zip(range(4), heads + [None] * 4) for t in pair if t is not None)

HEADER = """\
# Second-row heads {row2_h} as tools {row2_t} ({row2_x}). Generated by make_second_row_tools_cfg.py from the
# settings file; change that, not this file.
{build_line}# Install as extended/klipper/second_row_tools.cfg (printer.cfg includes extended/klipper/*.cfg).
#
# NEEDS the klippy patch {patch}.
# Without it Klipper stops at ready with "'extruder4'". A firmware update removes the patch: re-port it, or
# remove this file.
# Klipper also stops if any of the second-row heads is missing or unpowered (spare HUB board USB or 24 V off).
# The heads are found by their chip serial, in any port; after re-flashing them (printer firmware update) their
# by-id names change: update HEAD_FW in the generator (ls /dev/serial/by-id/ on the printer).
# Also needs rack_lift.cfg (the lift stepper and _RACK_ON / RACK_OFF).
#
# The row moves with the lift:
# - {row_note}
# - The row is UP exactly while the lift driver is on (output_pin rack_lift_enable = 1): it is raised from
#   the lower rest by UP_TURNS motor turns and held there. To lower it, the motor turns back and then switches
#   off; the winch only pulls, so the row rests on its stops. A Klipper start leaves the driver off, so the row
#   is DOWN after every start and blocks homing: SR_ROW_UP (also run by PRINT_START) raises it without homing.
# - After RACK_TEST_JOG / RACK_TEST_CYCLE the driver stays on at an unknown height: lower the row to its rest
#   and RACK_OFF before using tool changes or SR_ROW_*.
# - Every tool change that touches a second-row dock: bed down by BED_DROP from where it is (so a printed
#   part's top clears the lowered row), carriage forward (Y <= row2 idle Y), row down, park/pick, row up, bed
#   back to exactly its previous G-code Z. The carriage and bed moves run while the row swings (RESTORE_AT in
#   the generator). A change between rows parks the current head with its row
#   in place first. T0-T6 and PICK_/PARK_EXTRUDERn are wrapped; the originals are T990-T996 and _SR_BASE_*.
# - G28 raises the row first (original: G928). Z homing picks a head from Python; if the carriage is empty and
#   the last tool was {row2_t}, G28 picks T0 for it. The motion-test macros (SR_PICK_Hn etc.) don't move the row.
# - Unhomed, the row is only raised while the carriage's last known Y is in front of the row band. If it is
#   stuck in the band (a failed second-row change): SR_HOME_XY_ROW_DOWN homes XY with the row down and then
#   raises it, or move the carriage forward by hand (M84) and SR_ROW_UP FORCE=1.
# - Park sensors: {park_note}
# - Row locks: {lock_note}
# - SR_SWITCHES lists the state of every switch and lock (wiring checks).
# - No feeder modules, RFID, entangle detection, purge station or XYZ offsets for {row2_t} yet: their pre-extrude
#   is skipped and the stock discard position refuses them (it is on the plate).
# - Filament for {row2_t} is loaded by hand: SR_LOAD_FILAMENT / SR_UNLOAD_FILAMENT TOOL={row2_nums}. In the
#   AFC-Lite panel they are lanes {row2_lanes} (unit U1_2nd_Row, shown as "U1 2nd Row"), whose load/unload
#   buttons run those macros.
# - XYZ offsets: SR_XYZ_CALIBRATE (build plate off) measures all {n_tools} heads in one session; the stock wizard only does
#   T0-T3 and, with {n_tools} result slots, no longer saves.

{mcus}[printer]
max_physical_extruder_num: {n_tools}

[heater_fan power_fan]
heater: {heaters}
"""

TOOL_TEMPLATE = """
#################################################################
###    e{n} (second row, H{n})
#################################################################
[extruder{n}]
step_pin: e{n}:PA8
dir_pin: e{n}:PA9
enable_pin: !e{n}:PB2
microsteps: 16
rotation_distance: 4.95
nozzle_diameter: 0.400
filament_diameter: 1.750
max_extrude_only_accel: 5000
max_extrude_only_velocity: 100
max_extrude_cross_section: 500
heater_pin: e{n}:PB5
idle_hold_max_power: 0.5
active_hold_max_power: 1
pwm_cycle_time: 0.05
sensor_type: NTC_100K_3950_PRECISE
sensor_pin: e{n}:PA2
inductance_coil: extruder{n}
control: pid
pid_Kp: 33.540
pid_Ki: 9.317
pid_Kd: 30.186
min_temp: 0
max_temp: 300
min_temp_overshoot: 10
max_temp_overshoot: 10
min_extrude_temp: 170
max_extrude_only_distance: 200
smooth_time: 2
xy_park_position: {park}
y_idle_position: {y_idle}
extruder_grab_dir: False
horizontal_move_x: 11.5
retract_x_dist: 1.5
fast_move_speed: 400
slow_move_speed: 60
grab_speed: 10
switch_accel: 5000
insertion_buffer_dist: 5
park_detector: extruder{n}
fan: fan_generic e{n}_fan
switch_extruder_ctr_fan_pwm: False

[tmc2209 extruder{n}]
uart_pin: e{n}:PA15
run_current: 0.8
hold_current: 0.2
uart_address: 3
sense_resistor: 0.150
driver_IHOLDDELAY: 15
driver_TPOWERDOWN: 137

{park_detector}
[fan_generic e{n}_fan]
pin: e{n}:PB3
tachometer_pin: e{n}:PB4
tachometer_poll_interval: 0.001
cycle_time: 0.005
shutdown_speed: 0

[heater_fan e{n}_nozzle_fan]
pin: !e{n}:PB0
tachometer_pin: e{n}:PA10
heater: extruder{n}
heater_temp: 45
fan_speed: 1
probe_speed: 0.5
stepped_temp_table:
  45, 0.3
  60, 0.35
  70, 0.4
  100, 0.45
  140, 0.5
  160, 0.6
  180, 0.65
  200, 0.7
  220, 0.75
  230, 0.8
  240, 0.85
  260, 0.9
external_temp_sensor: cavity
external_temp_guard_range: -15.0, 45.0
external_temp_guard_fan_speed: 1.0
tachometer_poll_interval: 0.0005
max_power: 1
shutdown_speed: 0

[output_pin e{n}_heat_sw]
pin: !e{n}:PB7
value: 1
shutdown_value: 0

[filament_motion_sensor e{n}_filament]
switch_pin: e{n}:PA1
analog_range: 0 , 1504
detection_length: 0.5
extruder: extruder{n}
pause_on_runout: True

[inductance_coil extruder{n}]
z_offset: 0
pin: e{n}:PA0
freq_cal_mode: 1
capture_over_cnt: 200
cal_window_size: 5
cal_time_out: 2
max_freq: 1650000
min_freq: 1200000

[power_loss_check e{n}]
pin: e{n}:PB8
power_loss_trigger_time: 0.002
report_interval: 0
type_confirm_threshold: 2
"""

GUARDS = """
#################################################################
###    Second-row state, lift moves and tool changes
#################################################################
[gcode_macro _SR_ROW]
description: Second-row settings and state
variable_bed_drop: {bed_drop}
variable_bed_speed: {bed_speed}
variable_row2_front_y: {front_y}
variable_front_speed: {front_speed}
# Lift: motor turns from the lower rest to the row up (negative = up), speeds in turns/s, accelerations in
# turns/s^2, settle times in ms
variable_up_turns: {up_turns}
variable_raise_speed: {raise_speed}
variable_lower_speed: {lower_speed}
variable_raise_accel: {raise_accel}
variable_lower_accel: {lower_accel}
variable_raise_settle_ms: {raise_settle_ms}
variable_lower_settle_ms: {lower_settle_ms}
# Fraction of the raise time after which the bed starts back up
variable_restore_at: {restore_at}
variable_row2: {row2_list}
variable_tools: {tools_list}
# Bed Z (G-code coordinates) to go back to once the row is up again, set by _SR_BED_DROP
variable_restore_z: None
# True from a raise confirmed by the row-up switch until the next lowering, RACK_OFF or lift test: the switch
# opening in between is a drop (gcode_button sr_row_up)
variable_expect_up: False
gcode:
    {{% set up = printer['output_pin rack_lift_enable'].value > 0.5 %}}
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set ns = namespace(heads=[]) %}}
    {{% for e in v.tools %}}
        {{% set ns.heads = ns.heads + ['%s=%s' % (e, printer['park_detector ' ~ e].state)] %}}
    {{% endfor %}}
    {{action_respond_info("Second row: %s. %s" % ('UP' if up else 'DOWN', ns.heads|join(', ')))}}

[gcode_macro _SR_SAY]
# Console message (and klippy.log line) at its place in the sequence; action_respond_info inside a longer
# macro appears when that macro starts
gcode:
    {{action_respond_info(params.MSG|default(''))}}

[gcode_macro _SR_FAIL]
# Stops with MSG, readable on the touchscreen: it shows only the first ~80 characters of an error, and
# Klipper puts "Error evaluating 'gcode_macro ...': gcode.CommandError: " in front of every macro error.
# So MSG first goes out as an error line of its own, HINT (optional) as a console line, then _SR_STOP stops.
# No double quotes in MSG or HINT.
gcode:
    RESPOND TYPE=error MSG="{{params.MSG}}"
    {{% if params.HINT %}}
        RESPOND MSG="{{params.HINT}}"
    {{% endif %}}
    _SR_STOP MSG="{{params.MSG}}"

[gcode_macro _SR_STOP]
gcode:
    {{action_raise_error(params.MSG)}}

[gcode_macro _SR_BED_DROP]
# Lowers the bed (Z+ on the U1) by bed_drop from where it is, so the top of a printed part clears the lowered
# row, and keeps the starting Z for _SR_BED_RESTORE. Once per change: while a restore is pending, the bed is
# already down. If the drop doesn't fit in the Z travel: refused during a print, else the bed goes to the bottom.
# CHECK=1 only runs the checks: the row lowering runs them before the row starts, and drops the bed while it swings.
# FRONT=1 also moves the carriage in front of the row band (as _SR_CARRIAGE_TO_FRONT), in the same move.
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set check = params.CHECK|default(0)|int %}}
    {{% set pos = printer.gcode_move.position %}}
    {{% set oy = pos.y - printer.gcode_move.gcode_position.y %}}
    {{% set front = params.FRONT|default(0)|int and pos.y > v.row2_front_y %}}
    {{% if 'z' not in printer.toolhead.homed_axes %}}
        _SR_FAIL MSG="SR: home Z first (G28) so the bed can be lowered for the second row"
    {{% endif %}}
    {{% if v.restore_z is none %}}
        {{% set oz = pos.z - printer.gcode_move.gcode_position.z %}}
        {{% set zmax = printer.toolhead.axis_maximum.z %}}
        {{% set target = pos.z + v.bed_drop %}}
        {{% if target > zmax %}}
            {{% if printer.print_stats.state in ['printing', 'paused'] %}}
                _SR_FAIL MSG="{{'SR: bed cannot drop %.1f mm below Z %.1f: part too tall for row 2' % (v.bed_drop, pos.z)}}" HINT="{{'SR: the bed cannot drop %.1f mm below Z %.1f (max %.1f): the part may be too tall for a second-row change' % (v.bed_drop, pos.z, zmax)}}"
            {{% endif %}}
            {{% set target = zmax %}}
        {{% endif %}}
        {{% if not check %}}
            {{action_respond_info("SR: bed down for the second row, Z %.3f -> %.3f" % (pos.z, target))}}
            SET_GCODE_VARIABLE MACRO=_SR_ROW VARIABLE=restore_z VALUE={{'%.4f' % printer.gcode_move.gcode_position.z}}
            SAVE_GCODE_STATE NAME=_sr_bed
            G90
            {{% if front %}}
                G0 Y{{'%.3f' % (v.row2_front_y - oy)}} Z{{'%.3f' % (target - oz)}} F{{v.front_speed * 60}}
            {{% else %}}
                G0 Z{{'%.3f' % (target - oz)}} F{{v.bed_speed * 60}}
            {{% endif %}}
            RESTORE_GCODE_STATE NAME=_sr_bed
        {{% endif %}}
    {{% elif front and not check %}}
        _SR_CARRIAGE_TO_FRONT
    {{% endif %}}

[gcode_macro _SR_BED_RESTORE]
# Moves the bed back to exactly the Z kept by _SR_BED_DROP (G-code coordinates, so the new head's Z offset
# applies), only with the row up
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% if v.restore_z is not none and printer['output_pin rack_lift_enable'].value > 0.5 %}}
        SAVE_GCODE_STATE NAME=_sr_bed
        G90
        G0 Z{{'%.3f' % v.restore_z}} F{{v.bed_speed * 60}}
        RESTORE_GCODE_STATE NAME=_sr_bed
        SET_GCODE_VARIABLE MACRO=_SR_ROW VARIABLE=restore_z VALUE=None
    {{% endif %}}

[gcode_macro _SR_CARRIAGE_TO_FRONT]
# Moves the carriage in front of the second-row band (Y <= row2_front_y), machine coordinates
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set pos = printer.gcode_move.position %}}
    {{% if pos.y > v.row2_front_y %}}
        {{% if 'x' not in printer.toolhead.homed_axes or 'y' not in printer.toolhead.homed_axes %}}
            _SR_FAIL MSG="SR: home XY first (G28) so the carriage can leave the row area"
        {{% endif %}}
        {{% set oy = pos.y - printer.gcode_move.gcode_position.y %}}
        SAVE_GCODE_STATE NAME=_sr_front
        G90
        G0 Y{{'%.3f' % (v.row2_front_y - oy)}} F{{v.front_speed * 60}}
        RESTORE_GCODE_STATE NAME=_sr_front
    {{% endif %}}

[gcode_macro _SR_ROW_MOVE]
# DOWN=1 lowers the row, DOWN=0 raises it; nothing if it is already there. Lowering needs XYZ homed (bed down
# by bed_drop, carriage forward). Raising also works unhomed, because after a Klipper start the row rests
# down and blocks homing. Unhomed, the carriage can't be moved forward first: raising is refused while its
# last known Y is in the row band (a failed tool change or M84 keeps the position, a Klipper start reads 0).
# FORCE=1 raises anyway, after the carriage has been moved clear by hand.
# The lift moves with SYNC=0, so the toolhead moves queued after it run at the same time; SYNC=1 waits for it.
# With row switches fitted, the row's position is read after every move (and when it is already there), and a
# change stops before anything moves into the row band if they disagree (_SR_ROW_VERIFY).
# With row locks fitted, both open before the lift moves and the one for the new position closes after it (_SR_LOCK).
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set up = printer['output_pin rack_lift_enable'].value > 0.5 %}}
    {{% set homed_xy = 'x' in printer.toolhead.homed_axes and 'y' in printer.toolhead.homed_axes %}}
    {{% set rd = printer.configfile.settings['manual_stepper rack_lift'].rotation_distance %}}
    # Raise time (trapezoidal move, or triangular if it never reaches full speed), for the bed restore start
    {{% set d = v.up_turns|abs %}}
    {{% set t_up = 2 * (d / v.raise_accel) ** 0.5 if d * v.raise_accel < v.raise_speed ** 2
                   else d / v.raise_speed + v.raise_speed / v.raise_accel %}}
    # Also with the row already down: the stock switch would home XY itself, through G28, which raises it
    {{% if params.DOWN|int and not homed_xy %}}
        _SR_FAIL MSG="SR: home XY first (G28) before using the lowered second row"
    {{% endif %}}
    {{% if params.DOWN|int and up %}}
        _SR_BED_DROP CHECK=1
        M400
        SET_GCODE_VARIABLE MACRO=_SR_ROW VARIABLE=expect_up VALUE=False
{unlock}        MANUAL_STEPPER STEPPER=rack_lift MOVE=0 SPEED={{v.lower_speed * rd}} ACCEL={{v.lower_accel * rd}} SYNC=0
        _SR_BED_DROP FRONT=1
        MANUAL_STEPPER STEPPER=rack_lift SYNC=1
        G4 P{{v.lower_settle_ms}}
        RACK_OFF
{verify_moved_down}{lock_down}        _SR_SAY MSG="SR: second row down"
    {{% elif params.DOWN|int %}}
{verify_down}{lock_down}        _SR_BED_DROP
    {{% elif not up %}}
        {{% if homed_xy %}}
            _SR_CARRIAGE_TO_FRONT
        {{% elif printer.toolhead.position.y > v.row2_front_y and not params.FORCE|default(0)|int %}}
            _SR_FAIL MSG="SR: carriage in row band, XY unhomed: run SR_HOME_XY_ROW_DOWN" HINT="{{'SR: XY not homed and the carriage was last at Y %.1f, in the row band: raising the row could hit it. Either SR_HOME_XY_ROW_DOWN (no head caught in a dock), or motors off (M84), push the carriage forward by hand and SR_ROW_UP FORCE=1. Then G28.' % printer.toolhead.position.y}}"
        {{% endif %}}
        M400
{unlock}        _RACK_ON
        MANUAL_STEPPER STEPPER=rack_lift SET_POSITION=0
        MANUAL_STEPPER STEPPER=rack_lift MOVE={{v.up_turns * rd}} SPEED={{v.raise_speed * rd}} ACCEL={{v.raise_accel * rd}} SYNC=0
        {{% if 'z' in printer.toolhead.homed_axes %}}
            G4 P{{(t_up * v.restore_at * 1000)|int}}
            _SR_BED_RESTORE
        {{% endif %}}
        MANUAL_STEPPER STEPPER=rack_lift SYNC=1
        G4 P{{v.raise_settle_ms}}
{verify_moved_up}{lock_up}        _SR_SAY MSG="SR: second row up"
{in_place_up}    {{% endif %}}

[gcode_macro SR_ROW_DOWN]
description: Lower the second row with the lift (bed down by the drop and carriage forward first)
gcode:
    {{% if printer.print_stats.state in ['printing', 'paused'] %}}
        _SR_FAIL MSG="SR: not during a print"
    {{% endif %}}
    _SR_ROW_MOVE DOWN=1

[gcode_macro SR_ROW_UP]
description: Raise the second row with the lift; works unhomed (FORCE=1 if the carriage was moved clear by hand)
gcode:
    _SR_ROW_MOVE DOWN=0 FORCE={{params.FORCE|default(0)|int}}
    _SR_BED_RESTORE

[gcode_macro SR_HOME_XY_ROW_DOWN]
description: Recovery: home XY with the second row still down (carriage stuck in the row band), then raise the row
# The XY homing moves the carriage toward the front left, away from the row, so it can home there; homing Z
# (G28) then needs the row up. Only for a carriage that is free: a head caught half in a dock gets dragged.
# Without park switches the heads' interim sensors can't tell a half-latched head from a seated one: look first.
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% if printer.print_stats.state == 'printing' %}}
        _SR_FAIL MSG="SR: not during a print"
    {{% endif %}}
    {{% if printer['output_pin rack_lift_enable'].value > 0.5 %}}
        _SR_FAIL MSG="SR: the second row is up: use G28"
    {{% endif %}}
    {{% set ns = namespace(active=0, unknown=[]) %}}
    {{% for e in v.tools %}}
        {{% set s = printer['park_detector ' ~ e].state %}}
        {{% if s == 'ACTIVATE' %}}{{% set ns.active = ns.active + 1 %}}{{% endif %}}
        {{% if s != 'ACTIVATE' and s != 'PARKED' %}}{{% set ns.unknown = ns.unknown + [e] %}}{{% endif %}}
    {{% endfor %}}
    {{% if ns.unknown or ns.active > 1 %}}
        _SR_FAIL MSG="SR: head sensors not clean, a head may be caught: free it by hand" HINT="{{'SR: head sensors are not clean (%d on the carriage, unknown: %s): a head may be caught in a dock. Free it by hand (motors off), then retry.' % (ns.active, ns.unknown|join(', ') or 'none')}}"
    {{% endif %}}
    G928 X Y
    _SR_ROW_MOVE DOWN=0
    {{action_respond_info("SR: XY homed with the row down and the row raised: run G28 to home Z")}}

[gcode_macro SR_TOOL_CYCLE]
description: Pick the tools in turn through the normal tool changes (the row moves for {row2_t}). TOOLS={cycle} COUNT=1 DWELL=0 (s) PARK=1
# Physical tools (T<n> A0). The default order alternates rows, so every change also lowers and raises the row.
# Homes first if needed; PARK=1 parks the last head at the end. Stops at the first failed change.
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set tools = (params.TOOLS|default('{cycle}')).split(',') %}}
    {{% set count = params.COUNT|default(1)|int %}}
    {{% set dwell = params.DWELL|default(0)|float %}}
    {{% if printer.print_stats.state in ['printing', 'paused'] %}}
        _SR_FAIL MSG="SR: not during a print"
    {{% endif %}}
    {{% for t in tools %}}
        {{% if not t|trim|int(-1) in range(v.tools|length) %}}
            _SR_FAIL MSG="{{'SR: TOOLS must list tool numbers 0-%d, got %s' % (v.tools|length - 1, params.TOOLS)}}"
        {{% endif %}}
    {{% endfor %}}
    {{% if count < 1 or count > 100 or dwell < 0 or dwell > 60 %}}
        _SR_FAIL MSG="SR: COUNT 1-100, DWELL 0-60 s"
    {{% endif %}}
    {{% if not ('x' in printer.toolhead.homed_axes and 'y' in printer.toolhead.homed_axes and 'z' in printer.toolhead.homed_axes) %}}
        G28
    {{% endif %}}
    {{% for i in range(count) %}}
        {{% for t in tools %}}
            RESPOND MSG="SR_TOOL_CYCLE: cycle {{i + 1}}/{{count}}, T{{t|trim|int}}"
            T{{t|trim|int}} A0
            G4 P{{(dwell * 1000)|int}}
        {{% endfor %}}
    {{% endfor %}}
    {{% if params.PARK|default(1)|int %}}
        PARK_EXTRUDER
    {{% endif %}}
    RESPOND MSG="SR_TOOL_CYCLE: done, {{count}} x {{tools|length}} tool changes"

[gcode_macro _SR_FILAMENT_PREPARE]
# Load/unload helper for {row2_t}, which have no feeder and no purge station: home if needed, pick the head,
# bed down to Z >= 50 and the carriage to the front middle, so the purge falls onto the front of the plate
# (away from the rear strip under the raised row), then heat. TEMP=0 (or none): from the tool's material as
# set in the filament settings (AFC panel, SET_MATERIAL), 220 if unknown.
variable_material_temps: {{'PLA': 220, 'PETG': 240, 'ABS': 255, 'ASA': 260, 'TPU': 230, 'PA': 270, 'PC': 270}}
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set tool = params.TOOL|default(-1)|int %}}
    {{% set types = printer.print_task_config.filament_type %}}
    {{% set material = (types[tool] if tool >= 0 and tool < types|length else 'NONE')|upper %}}
    {{% set temp = params.TEMP|default(0)|int %}}
    {{% if temp == 0 %}}
        {{% set temp = printer['gcode_macro _SR_FILAMENT_PREPARE'].material_temps.get(material, 220) %}}
    {{% endif %}}
    {{action_respond_info("SR: T%d (%s): picking it and heating to %d" % (tool, material, temp))}}
    {{% if printer.print_stats.state in ['printing', 'paused'] %}}
        _SR_FAIL MSG="SR: not during a print"
    {{% endif %}}
    {{% if tool < 0 or tool >= v.tools|length or v.tools[tool] not in v.row2 %}}
        _SR_FAIL MSG="SR: TOOL must be {row2_range} (T0-T3 load through the feeders)"
    {{% endif %}}
    {{% if temp < 170 or temp > 300 %}}
        _SR_FAIL MSG="{{'SR: TEMP %d outside 170-300' % temp}}"
    {{% endif %}}
    {{% if not ('x' in printer.toolhead.homed_axes and 'y' in printer.toolhead.homed_axes and 'z' in printer.toolhead.homed_axes) %}}
        G28
    {{% endif %}}
    T{{tool}} A0
    SAVE_GCODE_STATE NAME=_sr_filament
    G90
    {{% if printer.gcode_move.gcode_position.z < 50 %}}
        G0 Z50 F600
    {{% endif %}}
    G0 X135 Y20 F12000
    RESTORE_GCODE_STATE NAME=_sr_filament
    M400
    M109 S{{temp}}

[gcode_macro SR_LOAD_FILAMENT]
description: Load filament into {row2_t} by hand: TOOL={row2_nums} [TEMP] LENGTH=80 SPEED=150 (mm/min). Picks the head, heats it at the front (TEMP from the set material by default), then turns the extruder slowly while you push the filament in.
# The extruder turns LENGTH mm at SPEED: push the filament into the head's inlet until the gears pull it in;
# the rest purges onto the plate. The head stays on the carriage: take the purged strand off the nozzle,
# then park it (PARK_EXTRUDER) or pick another tool.
gcode:
    {{% set tool = params.TOOL|default(-1)|int %}}
    {{% set temp = params.TEMP|default(0)|int %}}
    {{% set length = params.LENGTH|default(80)|float %}}
    {{% set speed = params.SPEED|default(150)|float %}}
    {{% if length <= 0 or length > 200 or speed <= 0 or speed > 600 %}}
        _SR_FAIL MSG="SR: LENGTH 0-200 mm, SPEED 0-600 mm/min"
    {{% endif %}}
    _SR_FILAMENT_PREPARE TOOL={{tool}} TEMP={{temp}}
    RESPOND MSG="SR: T{{tool}} is hot: push the filament into its inlet until the gears pull it in ({{'%.0f' % (length / speed * 60)}} s)"
    M83
    G1 E{{length}} F{{speed}}
    G1 E-1 F1800
    M400
    M104 S0
    M106 S255
    G4 P5000
    M107
    RESPOND MSG="SR: T{{tool}} loaded. Take the purged strand off the nozzle, then PARK_EXTRUDER or pick another tool."

[gcode_macro SR_UNLOAD_FILAMENT]
description: Unload filament from {row2_t} by hand: TOOL={row2_nums} [TEMP] EXTRA=30. Picks the head, heats it at the front (TEMP from the set material by default), forms the tip and retracts (stock sequence), then you pull the filament out.
# The stock CONTROL_RETRACT_ACTION purges a little and retracts about 70 mm with tip forming; EXTRA mm more
# retraction then clears the head's gears. The stock unload uses the feeder to pull it back: here it's by hand.
gcode:
    {{% set tool = params.TOOL|default(-1)|int %}}
    {{% set temp = params.TEMP|default(0)|int %}}
    {{% set extra = params.EXTRA|default(30)|float %}}
    {{% if extra < 0 or extra > 100 %}}
        _SR_FAIL MSG="SR: EXTRA 0-100 mm"
    {{% endif %}}
    _SR_FILAMENT_PREPARE TOOL={{tool}} TEMP={{temp}}
    CONTROL_RETRACT_ACTION EXTRUDER={{tool}}
    M83
    G1 E-{{extra}} F600
    M400
    M104 S0
    M106 S255
    G4 P5000
    M107
    RESPOND MSG="SR: T{{tool}} unloaded: pull the filament out of the head's inlet. Take any purge off the nozzle, then PARK_EXTRUDER or pick another tool."

[gcode_macro SR_XYZ_CALIBRATE]
description: XYZ offset calibration of all {n_tools} heads in one session, build plate removed. CLEAN=1 purges and wipes T0-T3 at their stations first ({row2_t} have none: their nozzles must be clean). TEMP=140 BED=55
# The stock steps of XYZ_OFFSET_CALIBRATE_ALL, for {all_t}: each head is picked (the row moves for {row2_t}), heated to
# TEMP and probed in the bed's calibration hole (X 13, Y 234.5, xyz_offset_calibration.cfg). The results are saved
# together, so every offset has the same reference (XY: centre of all heads, Z: T0); if any head fails, nothing is
# saved. The stock wizard only measures T0-T3 and, with {n_tools} result slots, never saves.
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set temp = params.TEMP|default(140)|int %}}
    {{% set bed = params.BED|default(55)|int %}}
    {{% if printer.print_stats.state in ['printing', 'paused'] %}}
        _SR_FAIL MSG="SR: not during a print"
    {{% endif %}}
    {{% if temp < 120 or temp > 200 or bed < 0 or bed > 80 %}}
        _SR_FAIL MSG="SR: TEMP 120-200, BED 0-80"
    {{% endif %}}
    M140 S{{bed}}
    {{% if not ('x' in printer.toolhead.homed_axes and 'y' in printer.toolhead.homed_axes and 'z' in printer.toolhead.homed_axes) %}}
        G28
    {{% endif %}}
    T0 A0
    # Refuses unless the build plate is off: the probe target is a hole in the bare bed
    DETECT_BED_PLATE PRESENCE=0
    {{% if params.CLEAN|default(1)|int %}}
        {{% set ptc = printer.print_task_config %}}
        {{% set material_temps = printer['gcode_macro _SR_FILAMENT_PREPARE'].material_temps %}}
        {{% for n in range(4) %}}
            # The head's real nozzle size and filament: the stock purge rate assumes 0.4 unless told (0.2 is slower)
            {{% set heat = material_temps.get(ptc.filament_type[n]|upper, 220) %}}
            RESPOND MSG="SR_XYZ_CALIBRATE: cleaning T{{n}} at {{heat}}"
            _EXTRUDER_OFFSET_ACTION_HEAT_T{{n}} HEAT_TEMP={{heat}}
            _EXTRUDER_OFFSET_ACTION_AUTO_CLEAN_T{{n}} NOZZLE_DIAMETER={{printer[v.tools[n]].nozzle_diameter}} SOFT={{1 if ptc.filament_soft[n] else 0}}
            M104 T{{n}} A0 S{{temp}}
        {{% endfor %}}
    {{% endif %}}
    M190 S{{bed}}
    {{% for n in range(v.tools|length) %}}
        RESPOND MSG="SR_XYZ_CALIBRATE: probing T{{n}}"
        T{{n}} A0
        M109 S{{temp}}
        XYZ_OFFSET_CALIBRATE
        M104 S0
    {{% endfor %}}
    EXTRUDER_OFFSET_ACTION_SAVE_RESULT FORCE_SAVE=0
    TURN_OFF_HEATERS
    G90
    G1 Z150 F1800
    PARK_EXTRUDER
    RESPOND MSG="SR_XYZ_CALIBRATE: done, offsets saved for T0-T6. Put the build plate back."

#################################################################
###    AFC-Lite lanes for {row2_t} (Extended Firmware "AFC Stub" panel in Fluidd/Mainsail)
#################################################################
# The lanes read material, colour and "loaded" (the head's own filament sensor) from print_task_config by
# tool index, which the klippy patch sized to {n_tools}. Without afc.cfg (AFC Stub off) there is no [AFC] and no panel;
# these sections then do nothing.
# No spaces: AFC_lane matches its unit by the last word of the unit name. Fluidd shows _ as a space.
[AFC_unit U1_2nd_Row]
enabled: True
{afc_lanes}
# CHANGE_TOOL, LANE_UNLOAD and TOOL_UNLOAD: same sections as in the Extended Firmware's afc.cfg, so this gcode
# replaces theirs (extended/klipper/ loads in name order, afc.cfg first). E0-E3 keep their body; {row2_t} have no
# feeder and load/unload by hand. Check these against afc.cfg after an Extended Firmware update.
[gcode_macro CHANGE_TOOL]
description: Change tool/lane with automatic load/unload
gcode:
    {{% set lane = params.LANE|default('E0') %}}
    {{% set index = printer['AFC_lane ' + lane].lane %}}
    {{% if printer['gcode_macro _SR_ROW'].tools[index] in printer['gcode_macro _SR_ROW'].row2 %}}
        SR_LOAD_FILAMENT TOOL={{index}}
    {{% else %}}
        M118 Changing to {{lane}} (index {{index}})...
        AUTO_FEEDING EXTRUDER={{index}} LOAD=1
        M118 Tool change to {{lane}} complete
    {{% endif %}}

[gcode_macro LANE_UNLOAD]
description: Unload filament for specified lane
gcode:
    {{% set lane = params.LANE|default('E0') %}}
    {{% set index = printer['AFC_lane ' + lane].lane %}}
    {{% if printer['gcode_macro _SR_ROW'].tools[index] in printer['gcode_macro _SR_ROW'].row2 %}}
        SR_UNLOAD_FILAMENT TOOL={{index}}
    {{% else %}}
        M118 Unloading {{lane}} (lane {{index}})...
        AUTO_FEEDING EXTRUDER={{index}} UNLOAD=1
        M118 Unload {{lane}} complete
    {{% endif %}}

[gcode_macro TOOL_UNLOAD]
description: Unload filament for specified tool
gcode:
    {{% set lane = params.LANE|default('E0') %}}
    {{% set index = printer['AFC_lane ' + lane].lane %}}
    {{% if printer['gcode_macro _SR_ROW'].tools[index] in printer['gcode_macro _SR_ROW'].row2 %}}
        SR_UNLOAD_FILAMENT TOOL={{index}}
    {{% else %}}
        M118 Unloading {{lane}} (lane {{index}})...
        AUTO_FEEDING EXTRUDER={{index}} UNLOAD=1
        M118 Unload {{lane}} complete
    {{% endif %}}

[gcode_macro _PRINT_START_SR_ROW_UP]
# PRINT_START runs every _PRINT_START_* macro, before the start G-code homes: the row has to be up for that
gcode:
    SET_GCODE_VARIABLE MACRO=_SR_ROW VARIABLE=restore_z VALUE=None
    _SR_ROW_MOVE DOWN=0

[gcode_macro _SR_PREPARE]
# Before a tool change. TOOL = physical tool index of the target, ACTION = SWITCH (Tn, PICK_EXTRUDERn) or
# PARK (PARK_EXTRUDERn). A change that involves the second row needs a homed Z for the bed drop, but the stock
# print start picks tools (first tool, SM_PRINT_CHECK_SWITCH_EXTRUDER) before it homes Z: home first, with the
# current head still on the carriage, then plan the change (_SR_PREPARE_RUN reads the state after homing).
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set tool = params.TOOL|int %}}
    {{% set target = v.tools[tool] if tool < v.tools|length else '' %}}
    {{% set ns = namespace(on='') %}}
    {{% for e in v.tools %}}
        {{% if printer['park_detector ' ~ e].state == 'ACTIVATE' %}}
            {{% set ns.on = e %}}
        {{% endif %}}
    {{% endfor %}}
    {{% set row2 = ns.on in v.row2 or (params.ACTION|default('SWITCH') != 'PARK' and target in v.row2) %}}
    {{% set homed = printer.toolhead.homed_axes %}}
    {{% if row2 and ('x' not in homed or 'y' not in homed) %}}
        _SR_SAY MSG="SR: homing first: a second-row change needs XYZ homed"
        G28
    {{% elif row2 and 'z' not in homed %}}
        _SR_SAY MSG="SR: homing Z first: the second-row change lowers the bed from its current height"
        G28 Z
    {{% endif %}}
    _SR_PREPARE_RUN {{rawparams}}

[gcode_macro _SR_PREPARE_RUN]
# Puts the row where the docks involved need it; across rows, parks the current head with its row in place
# and then moves the row for the target. _SR_FINISH raises the row again afterwards.
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set action = params.ACTION|default('SWITCH') %}}
    {{% set tool = params.TOOL|int %}}
    {{% set target = v.tools[tool] if tool < v.tools|length else '' %}}
    {{% set ns = namespace(on='') %}}
    {{% for e in v.tools %}}
        {{% if printer['park_detector ' ~ e].state == 'ACTIVATE' %}}
            {{% set ns.on = e %}}
        {{% endif %}}
    {{% endfor %}}
    {{% set docks = [] %}}
    {{% if action == 'PARK' %}}
        {{% set docks = [ns.on] if ns.on else [] %}}
    {{% elif ns.on != target %}}
        {{% set docks = ([ns.on] if ns.on else []) + [target] %}}
    {{% endif %}}
    {{% set ns2 = namespace(row2=False, stock=False) %}}
    {{% for d in docks %}}
        {{% if d in v.row2 %}}{{% set ns2.row2 = True %}}{{% else %}}{{% set ns2.stock = True %}}{{% endif %}}
    {{% endfor %}}
    {{% if ns2.row2 and ns2.stock %}}
        {{% set park_on = '_SR_BASE_PARK_' ~ (ns.on|upper) %}}
        {{action_respond_info("SR: %s -> %s crosses rows: parking %s first" % (ns.on, target, ns.on))}}
        {{% if ns.on in v.row2 %}}
            _SR_ROW_MOVE DOWN=1
            {{park_on}}
            _SR_ROW_MOVE DOWN=0
        {{% else %}}
            _SR_ROW_MOVE DOWN=0
            {{park_on}}
            _SR_ROW_MOVE DOWN=1
        {{% endif %}}
    {{% elif ns2.row2 %}}
        _SR_ROW_MOVE DOWN=1
    {{% elif ns2.stock %}}
        _SR_ROW_MOVE DOWN=0
    {{% endif %}}

[gcode_macro _SR_FINISH]
# After a tool change: row up (the bed may only rise again with the row up), bed back
gcode:
    _SR_ROW_MOVE DOWN=0
    _SR_BED_RESTORE

[gcode_macro G28]
# Homing needs the row up: the lowered row blocks the stock docks, and homing Z picks a head from Python
# (homing_xyz_override), past the Tn wrappers. With an empty carriage that is the tool Klipper had last; if
# that is {row2_t}, home XY and pick T0 first, so Z homing never picks from the raised row.
# G928 is the original (a letter+number command can only be renamed to another letter+number command).
rename_existing: G928
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set home_z = 'Z' in params or ('X' not in params and 'Y' not in params) %}}
    {{% set ns = namespace(parked=True) %}}
    {{% for e in v.tools %}}
        {{% if printer['park_detector ' ~ e].state != 'PARKED' %}}
            {{% set ns.parked = False %}}
        {{% endif %}}
    {{% endfor %}}
    _SR_ROW_MOVE DOWN=0
    {{% if home_z and ns.parked and printer.toolhead.extruder in v.row2 %}}
        {{action_respond_info("SR: G28 would pick %s (the last tool) from the raised row: picking T0 for Z homing" % printer.toolhead.extruder)}}
        G928 X Y
        T0 A0
    {{% endif %}}
    G928 {{rawparams}}

[gcode_macro SENSORLESS_HOME_X]
# Same section as the stock macro in printer.cfg, so this gcode replaces it. The stock homing calls it from
# inside G28 (homing_xyz_override -> _HOMING_PRECISE_COREXY_ADVANCED), and a macro cannot call itself: it
# calls the original G928 instead of G28. Otherwise the stock body.
gcode:
    G4 P2000
    G928 X

[gcode_macro SENSORLESS_HOME_Y]
# As SENSORLESS_HOME_X
gcode:
    G4 P1500
    G928 Y

#################################################################
###    Print-path stand-ins for {row2_t} (no feeder, start line or purge station)
#################################################################
[gcode_macro SM_PRINT_PREEXTRUDE_FILAMENT]
# First use of a tool in a print: the stock pre-extrude purges at the tool's discard position, which for
# {row2_t} is on the plate. Skipped for them; the prime tower purges instead.
rename_existing: _SR_SM_PRINT_PREEXTRUDE_FILAMENT_BASE
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set index = params.INDEX|default(-1)|int %}}
    {{% set map = printer.print_task_config.extruder_map_table %}}
    {{% set phys = map[index] if index >= 0 and index < map|length else -1 %}}
    {{% if phys >= 0 and phys < v.tools|length and v.tools[phys] in v.row2 %}}
        {{action_respond_info("SR: no purge station for %s, pre-extrude skipped" % v.tools[phys])}}
    {{% else %}}
        _SR_SM_PRINT_PREEXTRUDE_FILAMENT_BASE {{rawparams}}
    {{% endif %}}

[gcode_macro MOVE_TO_DISCARD_FILAMENT_POSITION]
# Same section as the stock macro in fluidd.cfg, so this gcode replaces it (extended/klipper/ loads later).
# Refuses {row2_t}, whose discard position is on the plate; otherwise the stock body.
gcode:
    {{% if printer.toolhead.extruder in printer['gcode_macro _SR_ROW'].row2 %}}
        _SR_FAIL MSG="{{'SR: %s has no purge station: map the first filament to T0-T3' % printer.toolhead.extruder}}" HINT="{{'SR: %s has no purge station (its stock discard position is on the plate). At a print start this means the first tool is in the second row: map the first-used filament to T0-T3.' % printer.toolhead.extruder}}"
    {{% endif %}}
    {{% if printer.toolhead.extruder == 'extruder' %}}
        MOVE_TO_XY_IDLE_POSITION_EXTRUDER X_OFFSET=3.5 Y_OFFSET=50.5 {{rawparams}}
    {{% else %}}
        MOVE_TO_XY_IDLE_POSITION_EXTRUDER X_OFFSET=-1.5 Y_OFFSET=50.5 {{rawparams}}
    {{% endif %}}
"""

START_LINE_STUB = """
[gcode_macro SM_PRINT_START_LINE_EXTRUDER_{n}]
# PRINT_START resets has_finished for every tool; the stock start lines exist for T0-T3 only
variable_has_finished: False
gcode:
    {{action_respond_info("SR: no start line for T{n}")}}
"""

T_WRAPPER = """
[gcode_macro T{n}]
# gcode_macro only renames a letter+number command to another letter+number command: T99{n} is the original
rename_existing: T99{n}
gcode:
    {{% set a = params.A|default(1)|int %}}
    {{% set phys = printer.print_task_config.extruder_map_table[{n}] if a != 0 else {n} %}}
    _SR_PREPARE TOOL={{phys}} ACTION=SWITCH
    T99{n} {{rawparams}}
    _SR_FINISH
"""

PP_WRAPPER = """
[gcode_macro {cmd}_{name}]
# The original is _SR_BASE_{cmd}_{name}: Klipper looks a command up by its name up to the first number, so
# the number has to come last (a name like _SR_PARK_EXTRUDER4_BASE can never be called)
rename_existing: _SR_BASE_{cmd}_{name}
gcode:
    _SR_PREPARE TOOL={n} ACTION={action}
    _SR_BASE_{cmd}_{name} {{rawparams}}
    _SR_FINISH
"""

AFC_LANE = """
[AFC_lane E{n}]
unit: U1_2nd_Row
lane: {n}
extruder: extruder{n}
toolhead_sensor: filament_motion_sensor e{n}_filament
"""

PARK_HALL = """\
[park_detector extruder{n}]
# Interim, no park switch fitted (PARK_SWITCHES in the generator): the head's "active" Hall sensor (stock
# active_pin, on the carriage when the line reads 0-47 kOhm), read the other way round: not on the carriage =
# PARKED. It can't tell a head seated in its holder from one that fell off.
pin: e{n}:PB1
analog_range: 47000.1, 1000000000
grab_valid_pin: e{n}:PA3
grab_valid_analog_range: 0, 390
"""

PARK_SWITCH = """\
[park_detector extruder{n}]
# As on the stock heads: PARKED = the park switch in the head's holder is closed and the head's own "active" Hall
# sensor says it is off the carriage, ACTIVATE = the other way round, anything else (a head that fell off, a
# broken switch wire) = UNKNOWN. NO microswitch, COM to GND, NO to {pin} (internal pull-up).
pin: ^!{pin}
active_pin: e{n}:PB1
active_analog_range: 0, 47000
grab_valid_pin: e{n}:PA3
grab_valid_analog_range: 0, 390
"""

# Inserted into _SR_ROW_MOVE: after a lift move (once it has really ended: M400), and with the row already there
VERIFY_MOVED = """\
        G4 P{settle}
        M400
        _SR_ROW_VERIFY UP={up}
"""
VERIFY_IN_PLACE = """\
        _SR_ROW_VERIFY UP={up}
"""

ROW_VERIFY = """
#################################################################
###    Row switches
#################################################################
[gcode_macro _SR_ROW_VERIFY]
# Reads the row switches with the row at rest: UP=1 it must be up, UP=0 seated on its lower stops. A failed check
# stops the tool change before the carriage moves into the row band. After a confirmed raise, the row-up switch
# opening counts as a drop (sr_row_up).
gcode:
    {{% set up = params.UP|int %}}
{checks}"""

DOWN_CHECK = """\
    {% set seated = printer['gcode_button sr_row_down'].state == 'PRESSED' %}
    {% if up and seated %}
        _SR_FAIL MSG="SR: row still on its lower stops after raising" HINT="SR: the row-down switch still reads pressed with the row raised: the lift did not move it (cable, drum), or the switch wire is broken. The lift is holding: support the row before RACK_OFF."
    {% elif not up and not seated %}
        _SR_FAIL MSG="SR: row not seated: row-down switch open after lowering" HINT="SR: the row-down switch reads open after lowering: the row is caught above its lower stops, or the switch is misplaced. Nothing moved into the row band. Look at the row before going on."
    {% endif %}
"""

UP_CHECK = """\
    {% set at_top = printer['gcode_button sr_row_up'].state == 'PRESSED' %}
    {% if up and not at_top %}
        _SR_FAIL MSG="SR: row not up: row-up switch open after raising" HINT="SR: the row-up switch reads open after raising: the row stopped short (cable slack or slip, UP_TURNS too small, an obstruction) or the switch is misplaced. The lift is holding: support the row before RACK_OFF."
    {% elif not up and at_top %}
        _SR_FAIL MSG="SR: row-up switch still pressed with the row down" HINT="SR: the row-up switch reads pressed with the row lowered: its wire is broken or it is stuck."
    {% endif %}
    {% if up %}
        SET_GCODE_VARIABLE MACRO=_SR_ROW VARIABLE=expect_up VALUE=True
    {% endif %}
"""

DOWN_BUTTON = """
[gcode_button sr_row_down]
# Row-down switch: NC microswitch at the lower stops, COM to GND, NC to {pin} (internal pull-up).
# PRESSED (contact open) = row seated. Read by _SR_ROW_VERIFY.
pin: ^{pin}
press_gcode:
release_gcode:
"""

UP_BUTTON = """
[gcode_button sr_row_up]
# Row-up switch: NC microswitch at the raised stop, COM to GND, NC to {pin} (internal pull-up).
# PRESSED (contact open) = row up. Read by _SR_ROW_VERIFY. Opening while the row is held up after a confirmed
# raise is a drop: {drop_note}
pin: ^{pin}
press_gcode:
release_gcode:
    {{% if printer['gcode_macro _SR_ROW'].expect_up %}}
{drop_action}    {{% endif %}}
"""

DROP_ACTIONS = {
    'shutdown': ('emergency stop (the lift driver stays on and keeps holding).',
                 '        {action_emergency_stop("SR: second row dropped: row-up switch opened while the row was held up")}\n'),
    'report': ('an error line only (ROW_DROP_ACTION = report, for setting the switch up).',
               '        RESPOND TYPE=error MSG="SR: row-up switch opened while the row was held up"\n'),
}

SR_SWITCHES = """
[gcode_macro SR_SWITCHES]
description: List the second-row switch states (wiring and setting up the switches)
gcode:
    {{% set lines = ['Second row: lift driver %s, drop watch %s' % ('ON' if printer['output_pin rack_lift_enable'].value > 0.5 else 'OFF', 'armed' if printer['gcode_macro _SR_ROW'].expect_up else 'off')] %}}
{lines}    {{action_respond_info(lines|join('\\n'))}}
"""

LOCK_SERVO = """
[servo sr_lock_{name}]
# {what}: SG90 on {pin} (6 V servo rail), open at {open_angle} deg, locked at {locked} deg.
# No initial angle: Klipper sends no pulses until a macro moves it, so a Klipper start leaves the lock where it is.
pin: {pin}
minimum_pulse_width: {min_pulse}
maximum_pulse_width: {max_pulse}
maximum_servo_angle: 180
"""

LOCK_MACROS = """
#################################################################
###    Row-lock servos
#################################################################
[gcode_macro _SR_LOCK]
# LOCK=upper|lower STATE=open|locked moves that lock and waits move_ms, unless the macros already put it there. A
# lock that isn't fitted is skipped. One servo moves at a time: one servo buck feeds all of them.
# State per lock: -1 unknown (no pulses sent since the Klipper start, or set by hand with SR_LOCK ANGLE=), 0 open,
# 1 locked.
variable_fitted: {fitted}
{angles}variable_state_upper: -1
variable_state_lower: -1
variable_move_ms: {move_ms}
gcode:
    {{% set v = printer['gcode_macro _SR_LOCK'] %}}
    {{% set lock = params.LOCK|lower %}}
    {{% set want = 1 if params.STATE|lower == 'locked' else 0 %}}
    {{% if lock in v.fitted and v['state_' ~ lock] != want %}}
        SET_SERVO SERVO=sr_lock_{{lock}} ANGLE={{v[lock ~ ('_locked' if want else '_open')]}}
        G4 P{{v.move_ms}}
        SET_GCODE_VARIABLE MACRO=_SR_LOCK VARIABLE=state_{{lock}} VALUE={{want}}
    {{% endif %}}

[gcode_macro _SR_LOCKS_OPEN]
# Both locks open: before every lift move, including the RACK_* lift tests and RACK_OFF (through _RACK_DISARM)
gcode:
    _SR_LOCK LOCK=upper STATE=open
    _SR_LOCK LOCK=lower STATE=open

[gcode_macro SR_LOCK]
description: Move a row lock by hand: LOCK=upper|lower STATE=open|locked, or ANGLE=<deg> to find its open and locked angles
# The tool changes open and close the locks themselves. ANGLE= is for setting a lock up: afterwards its state is
# unknown, so the next row move sends its open angle again.
gcode:
    {{% set v = printer['gcode_macro _SR_LOCK'] %}}
    {{% set lock = params.LOCK|default('')|lower %}}
    {{% set state = params.STATE|default('')|lower %}}
    {{% if printer.print_stats.state in ['printing', 'paused'] %}}
        _SR_FAIL MSG="SR: not during a print"
    {{% endif %}}
    {{% if lock not in v.fitted %}}
        _SR_FAIL MSG="{{'SR: LOCK must be a fitted lock: %s' % v.fitted|join(', ')}}"
    {{% endif %}}
    {{% if 'ANGLE' in params %}}
        {{% if params.ANGLE|float < 0 or params.ANGLE|float > 180 %}}
            _SR_FAIL MSG="SR: ANGLE must be 0-180"
        {{% endif %}}
        SET_SERVO SERVO=sr_lock_{{lock}} ANGLE={{params.ANGLE|float}}
        SET_GCODE_VARIABLE MACRO=_SR_LOCK VARIABLE=state_{{lock}} VALUE=-1
        G4 P{{v.move_ms}}
        _SR_SAY MSG="{{'SR: %s lock at %.1f deg (open %.1f, locked %.1f)' % (lock, params.ANGLE|float, v[lock ~ '_open'], v[lock ~ '_locked'])}}"
    {{% elif state in ['open', 'locked'] %}}
        _SR_LOCK LOCK={{lock}} STATE={{state}}
        _SR_SAY MSG="{{'SR: %s lock %s' % (lock, state)}}"
    {{% else %}}
        _SR_FAIL MSG="SR: give STATE=open or STATE=locked, or ANGLE=<deg>"
    {{% endif %}}
"""

# After a Klipper start the lift driver is off, but the upper lock may still hold a raised row: the macros assume the
# row is down after every start. With the row-up switch they can tell, and take a held row over.
LOCK_START_SWITCH = """
[delayed_gcode _sr_lock_start]
# After a Klipper start the lift driver is off, but the upper lock may still hold the raised row. If the row-up
# switch is pressed{and_not_seated}, the driver takes the row over where it is and it counts as up.
# Otherwise the upper lock opens.
initial_duration: 1
gcode:
    {{% set v = printer['gcode_macro _SR_ROW'] %}}
    {{% set rd = printer.configfile.settings['manual_stepper rack_lift'].rotation_distance %}}
    {{% if printer['gcode_button sr_row_up'].state == 'PRESSED'{seated_test} %}}
        MANUAL_STEPPER STEPPER=rack_lift SET_POSITION={{v.up_turns * rd}}
        _RACK_ON
        SET_GCODE_VARIABLE MACRO=_SR_LOCK VARIABLE=state_upper VALUE=1
        SET_GCODE_VARIABLE MACRO=_SR_ROW VARIABLE=expect_up VALUE=True
        _SR_SAY MSG="SR: row found up after the start, held by the upper lock: lift driver on, row counts as up"
    {{% else %}}
        _SR_LOCK LOCK=upper STATE=open
    {{% endif %}}
"""
LOCK_START_OPEN = """
[delayed_gcode _sr_lock_start]
# The macros assume the row is down after every Klipper start. Without a row-up switch they can't tell whether the
# upper lock still holds it up, so the upper lock opens: a row held up by it comes down, as at every start without
# the lock. Lower the row (SR_ROW_DOWN) before a restart.
initial_duration: 1
gcode:
    _SR_LOCK LOCK=upper STATE=open
"""

row_switches = [s for s in (ROW_DOWN_SWITCH, ROW_UP_SWITCH) if s]
if row_switches:
    fitted = ', '.join('%s %s' % (name, pin) for name, pin in (('down', ROW_DOWN_SWITCH), ('up', ROW_UP_SWITCH)) if pin)
    row_note = ('Row switches (%s) are read after every lift move and with the row\n#   already in place: '
                'a change stops if the row is not where it should be.' % fitted)
    if ROW_UP_SWITCH:
        row_note += ('\n#   Drop watch: the row-up switch opening while the row is held up ->\n#   %s'
                     % DROP_ACTIONS[ROW_DROP_ACTION][0])
else:
    row_note = ('No row switches fitted (wiring level 2 and up):\n#   the row '
                'position is trusted from the motor turns.')
if PARK_SWITCHES:
    park_note = ('park switch in the holder plus the head\'s own Hall sensor, as on the stock\n#   heads '
                 '(UNKNOWN = neither seated nor on the carriage): %s.' %
                 ', '.join('H%d %s' % (n, PARK_SWITCHES[n]) for n in sorted(PARK_SWITCHES)))
    rest = [n for n, _, _, _ in TOOLS if n not in PARK_SWITCHES]
    if rest:
        park_note += ('\n#   Heads %s: no switch yet, interim Hall sensor only.' %
                      ', '.join('H%d' % n for n in rest))
else:
    park_note = ('each head\'s own "active" Hall sensor, read inverted (not on the carriage =\n#   PARKED). It cannot '
                 'tell a head seated in its dock from one that fell off (park switches: level 3).')

lock_names = [name for name, _, _, _ in LOCKS]
if LOCKS:
    lock_note = ('%s. Both open before every lift move; after it, the lock for the new\n#   position closes '
                 '(SR_LOCK moves one by hand).' % ', '.join('%s %s' % (name, pin) for name, pin, _, _ in LOCKS))
    if 'upper' in lock_names:
        lock_note += ('\n#   The upper lock can hold a raised row through a Klipper restart: %s'
                      % ('with the row-up switch pressed at the start\n#   the driver takes the row over, else the '
                         'lock opens.' if ROW_UP_SWITCH else 'the upper lock opens at\n#   every start (no row-up '
                         'switch to tell), so lower the row before a restart.'))
else:
    lock_note = 'none fitted (wiring level 4).'

patch = 'the second-row mod patch'
if 'head-fw-file' in opts:
    patch = 'built into the second-row firmware image'
elif opts.get('firmware', '2.0.0-phase-2b2aa9c') != '2.0.0-phase-2b2aa9c':
    patch = 'the second-row mod patch for %s' % opts['firmware']
build_line = ''.join('# %s\n' % line for line in build_lines)
# Names and lists that depend on the number of heads, for HEADER and GUARDS
NAMES = dict(
    row2_h=HEADS_H, row2_t=ROW2_T, row2_e=ROW2_E, row2_x=ROW2_X, row2_nums=ROW2_NUMS, row2_range=ROW2_RANGE,
    row2_lanes='E4' if LAST == 4 else 'E4-E%d' % LAST, n_tools=N_TOOLS, all_t='T0-T%d' % LAST, cycle=CYCLE,
    row2_list=['extruder%d' % n for n, _, _, _ in TOOLS],
    tools_list=['extruder'] + ['extruder%d' % n for n in range(1, N_TOOLS)],
    heaters=', '.join(['extruder'] + ['extruder%d' % n for n in range(1, N_TOOLS)]),
    mcus=''.join('[mcu e%d]\nserial: /dev/serial/by-id/usb-Klipper_stm32f105xc-%s_%s-if00\n\n' % (n, HEAD_FW, chip)
                 for n, chip, _, _ in TOOLS))
out = [HEADER.format(row_note=row_note, park_note=park_note, lock_note=lock_note, patch=patch,
                     build_line=build_line, **NAMES)]
for n, _, park, _ in TOOLS:
    if n in PARK_SWITCHES:
        park_detector = PARK_SWITCH.format(n=n, pin=PARK_SWITCHES[n])
    else:
        park_detector = PARK_HALL.format(n=n)
    out.append(TOOL_TEMPLATE.format(n=n, park=park, y_idle=ROW2_FRONT_Y, park_detector=park_detector))
afc_lanes = ''.join(AFC_LANE.format(n=n) for n, _, _, _ in TOOLS)
verify = dict(verify_moved_down='', verify_down='', verify_moved_up='')
in_place_up = ''
if row_switches:
    verify = dict(verify_moved_down=VERIFY_MOVED.format(settle=SWITCH_SETTLE_MS, up=0),
                  verify_down=VERIFY_IN_PLACE.format(up=0),
                  verify_moved_up=VERIFY_MOVED.format(settle=SWITCH_SETTLE_MS, up=1))
    in_place_up = VERIFY_IN_PLACE.format(up=1)
# Row locks: both open before a lift move, the one for the new position closes after it (and with the row in place)
locks = dict(unlock=''.join('        _SR_LOCK LOCK=%s STATE=open\n' % n for n in lock_names),
             lock_up='        _SR_LOCK LOCK=upper STATE=locked\n' if 'upper' in lock_names else '',
             lock_down='        _SR_LOCK LOCK=lower STATE=locked\n' if 'lower' in lock_names else '')
in_place_up += locks['lock_up']
if in_place_up:
    in_place_up = '    {% else %}\n' + in_place_up
out.append(GUARDS.format(bed_drop=BED_DROP, bed_speed=BED_SPEED, front_y=ROW2_FRONT_Y, front_speed=FRONT_SPEED,
                         up_turns=UP_TURNS, raise_speed=RAISE_SPEED, lower_speed=LOWER_SPEED,
                         raise_accel=RAISE_ACCEL, lower_accel=LOWER_ACCEL, raise_settle_ms=RAISE_SETTLE_MS,
                         lower_settle_ms=LOWER_SETTLE_MS, restore_at=RESTORE_AT, afc_lanes=afc_lanes,
                         in_place_up=in_place_up, **verify, **locks, **NAMES))
if row_switches:
    out.append(ROW_VERIFY.format(checks=(DOWN_CHECK if ROW_DOWN_SWITCH else '') + (UP_CHECK if ROW_UP_SWITCH else '')))
    if ROW_DOWN_SWITCH:
        out.append(DOWN_BUTTON.format(pin=ROW_DOWN_SWITCH))
    if ROW_UP_SWITCH:
        note, action = DROP_ACTIONS[ROW_DROP_ACTION]
        out.append(UP_BUTTON.format(pin=ROW_UP_SWITCH, drop_note=note, drop_action=action))
if LOCKS:
    for name, pin, open_angle, locked in LOCKS:
        out.append(LOCK_SERVO.format(name=name, pin=pin, open_angle=open_angle, locked=locked,
                                     what='Upper row lock, holds the raised row' if name == 'upper'
                                     else 'Lower row lock, holds the row on its lower stops',
                                     min_pulse=SERVO_MIN_PULSE, max_pulse=SERVO_MAX_PULSE))
    angles = ''.join('variable_%s_open: %s\nvariable_%s_locked: %s\n' % (name, open_angle, name, locked)
                     for name, _, open_angle, locked in LOCKS)
    out.append(LOCK_MACROS.format(fitted=lock_names, angles=angles, move_ms=LOCK_MOVE_MS))
    if 'upper' in lock_names:
        if ROW_UP_SWITCH:
            out.append(LOCK_START_SWITCH.format(
                and_not_seated=" and the row-down switch isn't" if ROW_DOWN_SWITCH else '',
                seated_test=" and printer['gcode_button sr_row_down'].state != 'PRESSED'" if ROW_DOWN_SWITCH else ''))
        else:
            out.append(LOCK_START_OPEN)
lines = []
for name, pin, what in (('down', ROW_DOWN_SWITCH, 'seated'), ('up', ROW_UP_SWITCH, 'up')):
    if pin:
        lines.append("'row %s switch (%s): %%s (PRESSED = row %s)' %% printer['gcode_button sr_row_%s'].state"
                     % (name, pin, what, name))
    else:
        lines.append("'row %s switch: not fitted'" % name)
for n, _, _, _ in TOOLS:
    if n in PARK_SWITCHES:
        lines.append("'H%d park switch (%s): %%s, extruder%d %%s' %% ('closed' if printer['park_detector extruder%d']"
                     ".park_pin else 'open', printer['park_detector extruder%d'].state)" % (n, PARK_SWITCHES[n], n, n, n))
    else:
        lines.append("'H%d: no park switch, extruder%d %%s (interim Hall sensor)' %% "
                     "printer['park_detector extruder%d'].state" % (n, n, n))
for name, pin, _, _ in LOCKS:
    lines.append("'%s lock (%s): %%s' %% ['unknown', 'open', 'locked'][printer['gcode_macro _SR_LOCK'].state_%s + 1]"
                 % (name, pin, name))
out.append(SR_SWITCHES.format(lines=''.join('    {%% set lines = lines + [%s] %%}\n' % l for l in lines)))
for n, _, _, _ in TOOLS:
    out.append(START_LINE_STUB.format(n=n))
for n in range(N_TOOLS):
    out.append(T_WRAPPER.format(n=n))
for n in range(N_TOOLS):
    name = 'EXTRUDER' if n == 0 else 'EXTRUDER%d' % n
    out.append(PP_WRAPPER.format(cmd='PICK', name=name, n=n, action='SWITCH'))
    out.append(PP_WRAPPER.format(cmd='PARK', name=name, n=n, action='PARK'))
# ASCII only: written with the platform's default encoding, a non-ASCII character (e.g. a section sign) is not
# valid UTF-8 and Klipper then cannot open the file
with open(args[0], 'w', encoding='ascii', newline='\n') as f:
    f.write(''.join(out))
print('wrote', args[0])
# --rack-lift=OUT: rack_lift.cfg with this printer's lift Pico chip id in [mcu lift].
if 'rack-lift' in opts:
    template = opts.get('rack-lift-template', os.path.join(HERE, '..', 'pico_lift', 'rack_lift.cfg'))
    text = open(template, encoding='ascii').read().replace('\r\n', '\n')
    text, n = re.subn(r'(\[mcu lift\][^\[]*?\nserial: /dev/serial/by-id/usb-Klipper_rp2350-[0-9]+-[0-9]+_)\w+(-if00)',
                      r'\g<1>%s\g<2>' % LIFT_CHIP_ID, text, count=1)
    if n != 1:
        sys.exit('%s: no [mcu lift] serial line to fill in' % template)
    with open(opts['rack-lift'], 'w', encoding='ascii', newline='\n') as f:
        f.write(text)
    print('wrote', opts['rack-lift'])
