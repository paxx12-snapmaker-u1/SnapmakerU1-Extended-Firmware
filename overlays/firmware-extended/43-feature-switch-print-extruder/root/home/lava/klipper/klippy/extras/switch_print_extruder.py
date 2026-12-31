# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-PackageHomePage: https://github.com/paxx12-snapmaker-u1/SnapmakerU1-Extended-Firmware
# SPDX-FileCopyrightText: Copyright (c) 2026 @xtronets

# `SWITCH_PRINT_EXTRUDER EXTRUDER=<n>`: move the running print to toolhead `n` by hand.
#
# It does what the stock firmware does when a toolhead runs out of filament and auto-refill picks
# another one (`INNER_AUTO_REPLENISH_FILAMENT` in `print_task_config.py`), with the toolhead given
# instead of picked: pause the print if it is printing, give the new toolhead the old one's
# temperature, map every color the old toolhead printed to the new one, turn the old one off and
# `RESUME REPLENISH=1`, which changes the toolhead, purges and wipes it, and continues. The rest of
# the print, later color changes included, uses the new toolhead.

import copy
import logging

from . import filament_feed
from . import print_task_config as ptc_module

WAIT_PAUSE = 120.   # seconds for the print to reach `paused` after PAUSE (the current move, the park)


class SwitchPrintExtruder:
    def __init__(self, config):
        self.printer = config.get_printer()
        self.reactor = self.printer.get_reactor()
        self.gcode = self.printer.lookup_object('gcode')
        self.gcode.register_command('SWITCH_PRINT_EXTRUDER', self.cmd_SWITCH_PRINT_EXTRUDER,
                                    desc=self.cmd_SWITCH_PRINT_EXTRUDER_help)

    cmd_SWITCH_PRINT_EXTRUDER_help = ("Continue the running print on another toolhead: EXTRUDER=<0-3>, "
                                      "FORCE=1 allows another material")

    def _extruder(self, index):
        return self.printer.lookup_object('extruder' if index == 0 else 'extruder%d' % index, None)

    def _feed_infos(self, ptc):
        infos = {}
        for _, obj in (ptc.filament_feed_objects or self.printer.lookup_objects('filament_feed')):
            infos.update(obj.get_status(self.reactor.monotonic()))
        return infos

    def _check(self, gcmd, ptc, current, target, force):
        """Refuse a toolhead the print can't continue on; nothing has changed yet when this raises."""
        if target == current:
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: T%d is already printing" % target)
        new, old = self._extruder(target), self._extruder(current)
        if new is None or old is None:
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: no extruder for T%d" % target)
        if new.nozzle_diameter != old.nozzle_diameter or new.nozzle_volume_type != old.nozzle_volume_type:
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: T%d has another nozzle (%s %s) than T%d (%s %s)" % (
                target, new.nozzle_diameter, new.nozzle_volume_type, current, old.nozzle_diameter,
                old.nozzle_volume_type))
        cfg = ptc.print_task_config
        if not cfg['filament_exist'][target]:
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: no filament in T%d" % target)
        feed = self._feed_infos(ptc).get('extruder%d' % target)
        if feed is None:
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: no feeder for T%d" % target)
        if feed['channel_state'] != filament_feed.FEED_STA_LOAD_FINISH:
            # The checks the stock auto-refill makes on a toolhead whose loading did not finish
            runout = self.printer.lookup_object('filament_motion_sensor e%d_filament' % target, None)
            if not feed['module_exist'] or feed['disable_auto'] or not feed['filament_detected'] \
                    or runout is None or not runout.get_status(0)['enabled']:
                raise gcmd.error("SWITCH_PRINT_EXTRUDER: the filament of T%d is not loaded" % target)
        if not force and cfg['filament_type'][target] != cfg['filament_type'][current]:
            # The new toolhead gets the old one's temperature, so another material needs FORCE=1
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: T%d holds %s, T%d %s; FORCE=1 to switch anyway" % (
                target, cfg['filament_type'][target], current, cfg['filament_type'][current]))

    def _pause(self, gcmd, print_stats):
        if print_stats.state == 'paused':
            return
        gcmd.respond_info("SWITCH_PRINT_EXTRUDER: pausing")
        self.gcode.run_script_from_command("PAUSE\n")
        pause_resume = self.printer.lookup_object('pause_resume')
        if not pause_resume.is_paused:   # PAUSE refuses inside an excluded object, for one
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: the print did not pause")
        deadline = self.reactor.monotonic() + WAIT_PAUSE
        while print_stats.state != 'paused':
            now = self.reactor.monotonic()
            if now > deadline or print_stats.state not in ('printing', 'paused'):
                raise gcmd.error("SWITCH_PRINT_EXTRUDER: the print did not pause (%s)" % print_stats.state)
            self.reactor.pause(now + 0.2)

    def cmd_SWITCH_PRINT_EXTRUDER(self, gcmd):
        target = gcmd.get_int('EXTRUDER', minval=0, maxval=ptc_module.PHYSICAL_EXTRUDER_NUM - 1)
        force = gcmd.get_int('FORCE', 0) != 0
        ptc = self.printer.lookup_object('print_task_config')
        print_stats = self.printer.lookup_object('print_stats')
        toolhead = self.printer.lookup_object('toolhead')
        if print_stats.state not in ('printing', 'paused'):
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: no print is running (%s)" % print_stats.state)
        batch = self.printer.lookup_object('gcode_macro AUTO_FEEDING_BATCH', None)
        if batch is not None and batch.variables.get('doing', False):
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: filament is being loaded or unloaded")
        if getattr(ptc, 'is_exec_print_end_action', False):
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: the print is ending")
        resume = self.printer.lookup_object('gcode_macro INNER_RESUME', None)
        if resume is None:
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: INNER_RESUME is missing")

        toolhead.wait_moves()
        # A pause keeps the printing toolhead on the carriage, as the stock auto-refill expects
        current = toolhead.get_extruder().extruder_index
        self._check(gcmd, ptc, current, target, force)
        self._pause(gcmd, print_stats)
        if toolhead.get_extruder().extruder_index != current:
            raise gcmd.error("SWITCH_PRINT_EXTRUDER: the toolhead changed while pausing")
        # The pause stored the toolhead's temperature in INNER_RESUME's variables
        temp = resume.variables.get('last_extruder_temp', 0)
        logging.info("[switch_print_extruder] T%d -> T%d at %s", current, target, temp)

        old_name = self._extruder(current).name
        new_name = self._extruder(target).name
        toolhead.wait_moves()
        virtual_sdcard = self.printer.lookup_object('virtual_sdcard', None)
        if virtual_sdcard is not None:   # what power-loss recovery restarts with
            virtual_sdcard.record_pl_print_temperature_env({new_name: temp, old_name: 0}, ignore_pl_condition=True)
            virtual_sdcard.force_refresh_move_env_extruder(new_name)
        self.gcode.run_script_from_command(
            "SET_GCODE_VARIABLE MACRO=INNER_RESUME VARIABLE=extruder%d_temp VALUE=0\n" % current)
        self.gcode.run_script_from_command("M104 S0 T%d A0\n" % current)

        cfg = copy.deepcopy(ptc.print_task_config)
        for i in range(ptc_module.LOGICAL_EXTRUDER_NUM):
            if cfg['extruder_map_table'][i] == current:
                cfg['extruder_map_table'][i] = target
        cfg['extruders_used'][current] = False
        cfg['extruders_used'][target] = True
        cfg['flow_calib_extruders'][target] = True
        cfg['extruders_replenished'][current] = target
        cfg['reprint_info']['extruder_map_table'] = list(cfg['extruder_map_table'])
        cfg['reprint_info']['flow_calib_extruders'] = list(cfg['flow_calib_extruders'])
        cfg['reprint_info']['extruders_used'] = list(cfg['extruders_used'])
        ptc.print_task_config = cfg
        self.printer.update_snapmaker_config_file(ptc.config_path, cfg, ptc_module.DEFAULT_PRINT_TASK_CONFIG)

        gcmd.respond_info("SWITCH_PRINT_EXTRUDER: T%d -> T%d, resuming" % (current, target))
        ptc.perform_auto_replenish = True   # as the stock auto-refill: the runout check of the old toolhead stays quiet
        self.gcode.run_script_from_command("RESUME REPLENISH=1 REPLENISH_EXTRUDER=%d\n" % target)


def load_config(config):
    return SwitchPrintExtruder(config)
