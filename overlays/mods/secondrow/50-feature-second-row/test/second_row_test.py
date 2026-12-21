#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest


HERE = pathlib.Path(__file__).resolve().parent
SHARE = HERE.parent / "root/usr/local/share/second-row"
GENERATOR = SHARE / "make_second_row_tools_cfg.py"
SETTINGS = SHARE / "second_row.example.cfg"
RACK_TEMPLATE = SHARE / "rack_lift.cfg"
CONFIG_COMMAND = HERE.parent / "root/usr/local/bin/second-row-config"


class SecondRowGeneratorTest(unittest.TestCase):
    def run_generator(self, directory, settings, level=4):
        tools = directory / "second_row_tools.cfg"
        rack = directory / "rack_lift.cfg"
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                str(GENERATOR),
                f"--settings={settings}",
                f"--level={level}",
                "--head-fw=test-head-firmware",
                f"--rack-lift={rack}",
                f"--rack-lift-template={RACK_TEMPLATE}",
                str(tools),
            ],
            capture_output=True,
            text=True,
        )
        return result, tools, rack

    def test_level_four_generates_all_example_hardware(self):
        with tempfile.TemporaryDirectory() as temp:
            result, tools_path, rack_path = self.run_generator(pathlib.Path(temp), SETTINGS)
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

            tools = tools_path.read_text()
            rack = rack_path.read_text()
            self.assertIn("max_physical_extruder_num: 7", tools)
            for tool in range(4, 7):
                self.assertIn(f"[extruder{tool}]", tools)
                self.assertIn(f"[park_detector extruder{tool}]", tools)
            self.assertIn("[gcode_button sr_row_down]", tools)
            self.assertIn("[gcode_button sr_row_up]", tools)
            self.assertIn("[servo sr_lock_upper]", tools)
            self.assertIn("[servo sr_lock_lower]", tools)
            self.assertIn("REPLACE_WITH_LIFT_PICO_CHIP_ID", rack)

    def test_bad_settings_fail_without_output(self):
        with tempfile.TemporaryDirectory() as temp:
            directory = pathlib.Path(temp)
            settings = directory / "bad.cfg"
            settings.write_text(
                "[second_row]\n"
                "level: 1\n"
                "lift_chip_id: lift\n"
                "[head 4]\n"
                "chip_id: head\n"
                "park_position:\n"
                "idle_y: 184.6\n"
            )

            result, tools_path, rack_path = self.run_generator(directory, settings)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("park_position must be X,Y", result.stdout + result.stderr)
            self.assertFalse(tools_path.exists())
            self.assertFalse(rack_path.exists())

    @unittest.skipIf(os.name == "nt", "Windows symlink privileges are required")
    def test_runtime_command_links_and_disables_generated_configs(self):
        with tempfile.TemporaryDirectory() as temp:
            prefix = pathlib.Path(temp)
            share = prefix / "usr/local/share/second-row"
            config = prefix / "oem/printer_data/config/extended"
            klipper = config / "klipper"
            firmware = prefix / "home/lava/firmware_MCU/VERSION"
            share.mkdir(parents=True)
            klipper.mkdir(parents=True)
            firmware.parent.mkdir(parents=True)
            for name in ("make_second_row_tools_cfg.py", "rack_lift.cfg", "second_row.example.cfg"):
                shutil.copy2(SHARE / name, share / name)
            firmware.write_text("test-head-firmware\n")
            (config / "second_row.cfg").write_text(
                "[second_row]\n"
                "level: 0\n"
                "lift_chip_id: lift-id\n"
                "\n"
                "[head 4]\n"
                "chip_id: head-id\n"
                "park_position: 69.8,266.8\n"
                "idle_y: 184.6\n"
                "park_switch: lift:gpio0\n"
            )
            env = os.environ.copy()
            env["SECOND_ROW_PREFIX"] = str(prefix)

            enabled = subprocess.run(
                [sys.executable, "-I", str(CONFIG_COMMAND), "level", "1"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(enabled.returncode, 0, enabled.stdout + enabled.stderr)
            for name in ("second_row_tools.cfg", "rack_lift.cfg"):
                self.assertTrue((klipper / name).is_file())

            status = subprocess.run(
                [sys.executable, "-I", str(CONFIG_COMMAND), "status"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(status.stdout.strip(), "level1")

            disabled = subprocess.run(
                [sys.executable, "-I", str(CONFIG_COMMAND), "disable"],
                env=env,
                capture_output=True,
                text=True,
            )
            self.assertEqual(disabled.returncode, 0, disabled.stdout + disabled.stderr)
            self.assertFalse((klipper / "second_row_tools.cfg").exists())
            self.assertFalse((klipper / "rack_lift.cfg").exists())


if __name__ == "__main__":
    unittest.main()
