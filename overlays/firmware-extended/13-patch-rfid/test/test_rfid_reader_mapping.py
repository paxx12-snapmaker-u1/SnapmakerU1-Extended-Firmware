import configparser
import sys
import tempfile
import unittest
from unittest.mock import patch
from pathlib import Path


SCRIPT_DIR = Path(__file__).parents[1] / "root" / "usr" / "local" / "bin"
sys.path.insert(0, str(SCRIPT_DIR))

import rfid_reader_mapping


class ReaderMappingTests(unittest.TestCase):
    def test_parse_mapping_requires_a_permutation(self):
        self.assertEqual(rfid_reader_mapping.parse_mapping("0, 1, 3, 2"), (0, 1, 3, 2))
        for invalid in ("0,1,2", "0,1,2,4", "0,1,1,3", "a,b,c,d"):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                rfid_reader_mapping.parse_mapping(invalid)

    def test_assigning_an_occupied_toolhead_swaps_the_previous_reader(self):
        self.assertEqual(
            rfid_reader_mapping.set_reader_target((0, 1, 2, 3), reader=2, target=3),
            (0, 1, 3, 2),
        )
        self.assertEqual(
            rfid_reader_mapping.set_reader_target((0, 3, 2, 1), reader=0, target=1),
            (1, 3, 2, 0),
        )

    def test_swap_uses_physical_holders_on_an_existing_mapping(self):
        swap = rfid_reader_mapping.swap_reader_assignments
        self.assertEqual(swap((3, 2, 0, 1), 0, 2), (0, 2, 3, 1))
        with self.assertRaises(ValueError):
            swap((0, 1, 2, 3), 1, 1)

    def test_reduced_power_follows_physical_holders_across_sides(self):
        template = (Path(__file__).parents[2] / "64-app-openrfid/root"
                    / rfid_reader_mapping.POWER_TEMPLATE.lstrip("/"))
        with tempfile.TemporaryDirectory() as directory:
            routing = str(Path(directory) / "mapping.cfg")
            power = str(Path(directory) / "power.cfg")
            with patch.multiple(rfid_reader_mapping, POWER_TEMPLATE=template, OPENRFID_MAPPING_FILE=routing):
                rfid_reader_mapping._write_openrfid_mapping((2, 3, 1, 0), power)
            config = configparser.RawConfigParser()
            config.read(power)
            source = configparser.RawConfigParser()
            source.read(template)
            self.assertEqual(len(config.sections()), 2)
            for reader, target in ((2, 1), (3, 0)):
                self.assertEqual(dict(config[f"gpio_enabled_rfid_reader slot_{target}_reader"]),
                                 dict(source[f"gpio_enabled_rfid_reader slot_{reader}_reader"]))

    def test_openrfid_default_matches_the_factory_reader_layout(self):
        config = configparser.RawConfigParser()
        config.read_string(rfid_reader_mapping.render_openrfid_mapping((0, 1, 2, 3)))
        self.assertEqual(config.get("gpio_enabled_rfid_reader slot_0_reader", "rfid_reader"), "rfid_reader_left_side")
        self.assertEqual(config.get("gpio_enabled_rfid_reader slot_0_reader", "gpio_pins_high"), "upper_rfid_coils_enable_pin")
        self.assertEqual(config.get("gpio_enabled_rfid_reader slot_1_reader", "gpio_pins_high"), "lower_rfid_coils_enable_pin")
        self.assertEqual(config.get("gpio_enabled_rfid_reader slot_2_reader", "rfid_reader"), "rfid_reader_right_side")
        self.assertEqual(config.get("gpio_enabled_rfid_reader slot_2_reader", "gpio_pins_high"), "upper_rfid_coils_enable_pin")
        self.assertEqual(config.get("gpio_enabled_rfid_reader slot_3_reader", "gpio_pins_high"), "lower_rfid_coils_enable_pin")

    def test_right_side_swap_routes_top_right_holder_to_toolhead_four(self):
        config = configparser.RawConfigParser()
        config.read_string(rfid_reader_mapping.render_openrfid_mapping((0, 1, 3, 2)))
        top_right_as_head_four = config["gpio_enabled_rfid_reader slot_3_reader"]
        bottom_right_as_head_three = config["gpio_enabled_rfid_reader slot_2_reader"]
        self.assertEqual(top_right_as_head_four["rfid_reader"], "rfid_reader_right_side")
        self.assertEqual(top_right_as_head_four["gpio_pins_high"], "upper_rfid_coils_enable_pin")
        self.assertEqual(bottom_right_as_head_three["rfid_reader"], "rfid_reader_right_side")
        self.assertEqual(bottom_right_as_head_three["gpio_pins_high"], "lower_rfid_coils_enable_pin")

    def test_cross_side_mapping_selects_the_correct_reader_chip(self):
        config = configparser.RawConfigParser()
        config.read_string(rfid_reader_mapping.render_openrfid_mapping((2, 1, 0, 3)))
        self.assertEqual(config["gpio_enabled_rfid_reader slot_0_reader"]["rfid_reader"], "rfid_reader_right_side")
        self.assertEqual(config["gpio_enabled_rfid_reader slot_0_reader"]["gpio_pins_high"], "upper_rfid_coils_enable_pin")
        self.assertEqual(config["gpio_enabled_rfid_reader slot_2_reader"]["rfid_reader"], "rfid_reader_left_side")


if __name__ == "__main__":
    unittest.main()
