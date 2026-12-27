"""tools/wheel_setup.py: which axis the clutch pedal is, and what it writes for the plugin."""

from __future__ import annotations

import configparser
import importlib.util
import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("wheel_setup", REPO / "tools" / "wheel_setup.py")
wheel_setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(wheel_setup)


class WheelSetup(unittest.TestCase):
    def test_finds_the_pedal_that_moved_and_its_direction(self):
        rest = (32767, 32767, 65535, 65535, 0, 0)
        half = (30000, 32767, 30000, 65535, 0, 0)
        down = (30000, 32767, 0, 65535, 0, 0)
        self.assertEqual(wheel_setup.clutch_axis([rest, half, down, half, rest]), (2, 65535, 0))

    def test_first_reading_before_the_wheel_has_reported(self):
        """Windows gives 32767 for every axis until the wheel sends something."""
        blank = (32767,) * 4 + (0, 0)
        self.assertEqual(
            wheel_setup.clutch_axis([blank, (32767, 32767, 0, 32767, 0, 0), (32767, 32767, 65535, 32767, 0, 0)]),
            (2, 65535, 0),
        )

    def test_percent_and_the_silent_wheel(self):
        self.assertEqual([wheel_setup.pressed_percent(v, 65535, 0) for v in (65535, 32768, 0)], [0, 50, 100])
        self.assertTrue(wheel_setup.silent((32767, 32767, 32767, 32767, 0, 0)))
        self.assertFalse(wheel_setup.silent((32767, 65535, 65535, 65535, 0, 0)))

    def test_steering_is_never_the_clutch(self):
        self.assertIsNone(wheel_setup.clutch_axis([(0, 5, 5, 5, 0, 0), (65535, 5, 5, 5, 0, 0)]))

    def test_ini_has_every_key_the_plugin_reads(self):
        ini = configparser.ConfigParser()
        ini.read_string(wheel_setup.ini_text(0x046D, 0xC24F, 2, 65535, 0))
        source = (REPO / "tools/asi/src/mod_gearbox.cpp").read_text(encoding="utf-8")
        keys = set(re.findall(r'(?:num|button)\("(\w+)"', source)) | {"device"}
        self.assertEqual(set(ini["wheel"]), keys)
        self.assertEqual(ini["wheel"]["clutch_axis"], "3")


class GearboxTable(unittest.TestCase):
    def test_table_is_well_formed(self):
        rows = [
            line.split("\t")
            for line in (REPO / "tools/asi/dsfcars-gearbox.txt").read_text(encoding="utf-8").splitlines()
            if "\t" in line
        ]
        self.assertGreater(len(rows), 300)
        self.assertEqual({r[1] for r in rows}, {"manual", "seq", "dct", "amt", "auto", "cvt", "single"})
        names = [r[0].lower() for r in rows]
        self.assertEqual(len(names), len(set(names)))


if __name__ == "__main__":
    unittest.main()
