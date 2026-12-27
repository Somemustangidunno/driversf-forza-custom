"""tools/wheel_setup.py: which axis the clutch pedal is, and what it writes for the plugin."""

from __future__ import annotations

import importlib.util
import re
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("wheel_setup", REPO / "tools" / "wheel_setup.py")
wheel_setup = importlib.util.module_from_spec(spec)


sys.modules["wheel_setup"] = wheel_setup  # dataclasses look their module up
spec.loader.exec_module(wheel_setup)
W = wheel_setup
WHEEL, SHIFTER = "044F:B66E", "044F:B660"


class Driver:
    """Somebody who does what the tool asks: a wheel with its pedals on Z, R and U, and a shifter of its own."""

    PEDALS = {"GAS": 2, "BRAKE": 3, "CLUTCH": 4}  # noqa: RUF012 (a stand-in, never changed)
    PRESSES = {"RIGHT paddle": (WHEEL, 2), "LEFT paddle": (WHEEL, 1), "FIRST": (SHIFTER, 1), "SECOND": (SHIFTER, 2), "REVERSE": (SHIFTER, 8),  # noqa: RUF012 (a stand-in, never changed)
               "YES": (WHEEL, 7), "NO /": (WHEEL, 8), "HANDBRAKE button": (WHEEL, 3), "RAM": (WHEEL, 4), "BOOST": (WHEEL, 5), "MAP": None}  # fmt: skip

    def __init__(self) -> None:
        self.now = self.since = 0.0
        self.asked, self.shown = "", []

    def say(self, text: str) -> None:
        self.shown.append(text)
        if not text.startswith(" "):
            self.asked, self.since = text, self.now

    def wait(self, seconds: float) -> None:
        self.now += max(seconds, 0.05)

    def read(self):
        axes, buttons, t = [32767, 0, 0, 0, 65535, 0], {WHEEL: 0, SHIFTER: 0}, self.now - self.since
        if 1 < t < 2:
            if "STEERING" in self.asked:
                axes[0] = 60000
            for word, axis in self.PEDALS.items():
                if f"the {word} pedal" in self.asked:
                    axes[axis] = 0 if word == "CLUTCH" else 65535
            for words, press in self.PRESSES.items():
                if words in self.asked and press:
                    buttons[press[0]] = 1 << (press[1] - 1)
        return {WHEEL: (tuple(axes), buttons[WHEEL]), SHIFTER: ((32767,) * 4 + (0, 0), buttons[SHIFTER])}

    def interview(self, known: bool = False):
        ask = W.Asker(self.read, self.say, lambda: False, lambda: self.now, self.wait)
        return W.interview(ask, lambda _: known)


class WheelSetup(unittest.TestCase):
    def test_asks_through_an_unknown_wheel_with_its_own_shifter(self):
        setup = Driver().interview()
        self.assertEqual(
            setup.values,
            {
                "device": WHEEL,
                "gas_axis": 3,
                "gas_up": 0,
                "gas_down": 65535,
                "brake_axis": 4,
                "brake_up": 0,
                "brake_down": 65535,
                "clutch_axis": 5,
                "clutch_up": 65535,
                "clutch_down": 0,
                "shift_up": 2,
                "shift_down": 1,
                "first_gear": 1,
                "reverse": 8,
                "shifter": SHIFTER,
            },
        )
        self.assertEqual(setup.notes, [])
        self.assertEqual(
            {k: v for k, v in setup.buttons.items() if v},
            {"confirm": 7, "back": 8, "handbrake": 3, "ram": 4, "boost": 5},
        )

    def test_a_wheel_the_game_knows_keeps_its_pedals_and_buttons(self):
        setup = Driver().interview(known=True)
        self.assertNotIn("gas_axis", setup.values)
        self.assertEqual((setup.values["clutch_axis"], setup.buttons), (5, {}))

    def test_moved_axis(self):
        rest, down = (32767, 32767, 65535, 65535, 0, 0), (30000, 32767, 0, 65535, 0, 0)
        self.assertEqual(W.moved_axis([rest, down, rest]), (2, 65535, 0))
        self.assertIsNone(W.moved_axis([rest, down, rest], skip=(2,)))
        self.assertTrue(W.silent((32767, 32767, 32767, 32767, 0, 0)))
        self.assertEqual([W.pressed_percent(v, 65535, 0) for v in (65535, 32768, 0)], [0, 50, 100])

    def test_control_set(self):
        template = "ACTION\tActivate_Ram\r\n\tBUTTON\r\n\tBUTTON_DI_06\r\nEND\r\nACTION\tZoom_Minimap\r\n\tBUTTON\r\n\tBUTTON_DI_08\r\nEND\r\n"
        template += "ACTION\tZap_Move_BackForward\r\n\tAXIS\r\n\tBUTTON_DI_06\r\n\tBUTTON_DI_05\r\nEND\r\nACTION\tMenu_Up\r\n\tBUTTON\r\n\tBUTTON_DI_POV1_UP\r\nEND"
        got = [x.strip() for x in W.control_set(template, Driver().interview()).split("\r\n")]
        self.assertEqual([x for x in got if x.startswith(("BUTTON_", "NULL"))],
                         ["BUTTON_DI_04", "NULL", "BUTTON_DI_01", "BUTTON_DI_02", "BUTTON_DI_POV1_UP"])  # fmt: skip
        self.assertTrue(got[0].startswith(W.MARK))

    def test_writes_only_where_the_game_has_no_file(self):
        with tempfile.TemporaryDirectory() as folder:
            game, setup = Path(folder), Driver().interview()
            g29 = W.input_folder(game, W.G29)
            g29.mkdir(parents=True)
            (g29 / "ControlSet3.txt").write_text(
                "ACTION\tActivate_Ram\n\tBUTTON\n\tBUTTON_DI_06\nEND\n", encoding="ascii"
            )
            (g29 / "ForceFeedback.ini").write_text("x", encoding="ascii")
            W.write(game, game, setup, lambda _: None)
            target = W.input_folder(game, WHEEL) / "ControlSet3.txt"
            self.assertIn("BUTTON_DI_04", target.read_text(encoding="ascii"))
            self.assertTrue((target.parent / "ForceFeedback.ini").is_file())
            target.write_text("the game's own", encoding="ascii")
            W.write(game, game, setup, lambda _: None)
            self.assertEqual(target.read_text(encoding="ascii"), "the game's own")

    def test_a_report_is_a_profile(self):
        setup = Driver().interview()
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "044F_B66E.ini").write_text(W.ini_text(setup) + "; Press it.\n", encoding="utf-8")
            again = W.profile(WHEEL, Path(folder))
            self.assertEqual(
                (again.values, again.buttons), ({k: str(v) for k, v in setup.values.items()}, setup.buttons)
            )
            self.assertIsNone(W.profile(SHIFTER, Path(folder)))

    def test_the_plugin_reads_every_key(self):
        source = (REPO / "tools/asi/src/mod_gearbox.cpp").read_text(encoding="utf-8")
        keys = set(re.findall(r'(?:button|device)\("(\w+)"', source))
        keys |= {f"{a}_{end}" for a in re.findall(r'axis\("(\w+)"', source) for end in ("axis", "up", "down")}
        self.assertLessEqual(set(Driver().interview().values) | set(W.G29_VALUES), keys)


class GearboxTable(unittest.TestCase):
    def test_table_is_well_formed(self):
        rows = [
            line.split("\t")
            for line in (REPO / "tools/asi/dsfcars-gearbox.txt").read_text(encoding="utf-8").splitlines()
            if "\t" in line
        ]
        self.assertGreater(len(rows), 300)
        self.assertEqual({r[1] for r in rows}, {"manual", "seq", "dct", "amt", "auto", "tip", "cvt", "single"})
        names = [r[0].lower() for r in rows]
        self.assertEqual(len(names), len(set(names)))


if __name__ == "__main__":
    unittest.main()
