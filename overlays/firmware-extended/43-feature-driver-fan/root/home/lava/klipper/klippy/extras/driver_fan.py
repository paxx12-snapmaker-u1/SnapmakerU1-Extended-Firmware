# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @intensivecarebear80
#
# driver_fan: give stepper drivers a target temperature on a heater_fan's speed
#
# Snapmaker U1: [heater_fan power_fan] cools the mainboard and PSU but only follows the nozzles, so the X/Y TMC2240
# drivers can run hot while the nozzles are cold. This raises that fan's speed from the drivers' own temperatures:
# below target_temp it leaves the fan alone; from target_temp up it runs at least min_speed, rising to 100% at
# full_temp. The fan's own (nozzle) rules keep working: the fan runs at whichever speed is higher.
#
# [driver_fan]
# fan: power_fan                              # the heater_fan to boost
# drivers: stepper_x, stepper_y               # steppers whose drivers report a temperature (TMC2240)
# target_temp: 55                             # start boosting at this driver temperature (°C)
# full_temp: 75                               # 100% at this temperature
# min_speed: 0.4                              # speed when the boost starts
# hysteresis: 3                               # stop boosting below target_temp - hysteresis
#
# G-code: SET_DRIVER_FAN [TARGET=<°C>] [FULL=<°C>] [MIN_SPEED=<0-1>]  (until restart; edit the config to keep it)
#         DRIVER_FAN_STATUS
# Status (printer.driver_fan): target_temp, full_temp, min_speed, temperature (hottest driver), boost (0-1), boosting

DRIVER_TYPES = ("tmc2240", "tmc2130", "tmc2208", "tmc2209", "tmc2660", "tmc5160")


class DriverFan:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.fan_name = config.get("fan", "power_fan")
        self.stepper_names = [s.strip() for s in config.get("drivers", "stepper_x, stepper_y").split(",") if s.strip()]
        self.target = config.getfloat("target_temp", 55., minval=20., maxval=140.)
        self.full = config.getfloat("full_temp", 75., above=self.target, maxval=150.)
        self.min_speed = config.getfloat("min_speed", .4, minval=0., maxval=1.)
        self.hyst = config.getfloat("hysteresis", 3., minval=0., maxval=20.)
        self.fan = None
        self.drivers = []
        self.requested = 0.      # what the heater_fan last asked for
        self.boost = 0.
        self.boosting = False
        self.hottest = None
        self.printer.register_event_handler("klippy:connect", self._connect)
        gcode = self.printer.lookup_object("gcode")
        gcode.register_command("SET_DRIVER_FAN", self.cmd_SET_DRIVER_FAN, desc="Change the driver fan target")
        gcode.register_command("DRIVER_FAN_STATUS", self.cmd_DRIVER_FAN_STATUS, desc="Show driver temperatures and boost")

    def _connect(self):
        hf = self.printer.lookup_object("heater_fan " + self.fan_name, None)
        if hf is None or not hasattr(hf, "fan"):
            raise self.printer.config_error("driver_fan: no [heater_fan %s]" % self.fan_name)
        for name in self.stepper_names:
            obj = next((self.printer.lookup_object("%s %s" % (t, name), None) for t in DRIVER_TYPES
                        if self.printer.lookup_object("%s %s" % (t, name), None) is not None), None)
            if obj is None:
                raise self.printer.config_error("driver_fan: no TMC driver for %s" % name)
            self.drivers.append((name, obj))
        self.fan = hf.fan
        # every speed the heater_fan sets passes through here, so the boost is never undone by its own rules
        self._orig_set_speed = self.fan.set_speed
        self.fan.set_speed = self._set_speed
        self.requested = getattr(self.fan, "last_fan_value", 0.) or 0.
        self.reactor.register_timer(self._tick, self.reactor.monotonic() + 2.)

    def _set_speed(self, print_time, value, *args, **kwargs):
        self.requested = value
        return self._orig_set_speed(print_time, max(value, self.boost), *args, **kwargs)

    def _hottest(self, eventtime):
        temps = []
        for _, obj in self.drivers:
            try:
                t = obj.get_status(eventtime).get("temperature")
            except Exception:
                t = None
            if isinstance(t, (int, float)):
                temps.append(t)
        return max(temps) if temps else None   # None while the motors are off: an idle driver doesn't heat

    def _tick(self, eventtime):
        t = self.hottest = self._hottest(eventtime)
        if t is None:
            self.boosting = False
        elif t >= self.target:
            self.boosting = True
        elif t < self.target - self.hyst:
            self.boosting = False
        if self.boosting and t is not None:
            frac = min(1., max(0., (t - self.target) / (self.full - self.target)))
            boost = self.min_speed + (1. - self.min_speed) * frac
        else:
            boost = 0.
        if abs(boost - self.boost) >= .02 or (boost == 0.) != (self.boost == 0.):
            self.boost = boost
            print_time = self.fan.get_mcu().estimated_print_time(self.reactor.monotonic() + .1)
            self._orig_set_speed(print_time, max(self.requested, boost))
        return eventtime + 1.

    def get_status(self, eventtime):
        return {"target_temp": self.target, "full_temp": self.full, "min_speed": self.min_speed,
                "temperature": self.hottest, "boost": round(self.boost, 2), "boosting": self.boosting}

    def cmd_SET_DRIVER_FAN(self, gcmd):
        target = gcmd.get_float("TARGET", self.target, minval=20., maxval=140.)
        full = gcmd.get_float("FULL", max(self.full, target + 5.), above=target, maxval=150.)
        self.target, self.full = target, full
        self.min_speed = gcmd.get_float("MIN_SPEED", self.min_speed, minval=0., maxval=1.)
        gcmd.respond_info("driver_fan: boost from %.0f°C (%.0f%%) to 100%% at %.0f°C"
                          % (self.target, self.min_speed * 100, self.full))

    def cmd_DRIVER_FAN_STATUS(self, gcmd):
        temps = ", ".join("%s %s" % (n, "off" if t is None else "%.0f°C" % t)
                          for n, t in ((n, o.get_status(self.reactor.monotonic()).get("temperature")) for n, o in self.drivers))
        gcmd.respond_info("driver_fan: %s; target %.0f°C, full %.0f°C; %s fan at %.0f%% (boost %.0f%%, nozzle rules %.0f%%)"
                          % (temps, self.target, self.full, self.fan_name, max(self.requested, self.boost) * 100,
                             self.boost * 100, self.requested * 100))


def load_config(config):
    return DriverFan(config)
