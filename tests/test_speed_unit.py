"""The speedometer's unit: chosen in the installer, kept by an update, set on its own; and a badge cut from a car's texture."""

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from dsfforza.build import install, install_ops
from dsfforza.game import gui_assets

SHIPPED = "[archive]\npackages=1\n[units]\n; speeds: mph, kmh or game\nspeed=game\n[emp]\nenabled=1\n"


class SpeedUnit(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.game = Path(tmp.name)
        (self.game / "Driver.exe").write_bytes(b"exe")
        self.settings = self.game / "plugins" / "dsfcars.ini"

    def test_an_update_keeps_the_players_unit(self):
        self.assertEqual(install_ops.with_speed_unit(SHIPPED, self.game, None), SHIPPED)
        self.settings.parent.mkdir()
        self.settings.write_text("[units]\nspeed=kmh\n", encoding="utf-8")
        kept = SHIPPED.replace("speed=game", "speed=kmh")
        self.assertEqual(install_ops.with_speed_unit(SHIPPED, self.game, None), kept)
        self.assertEqual(
            install_ops.with_speed_unit(SHIPPED, self.game, "mph"), SHIPPED.replace("speed=game", "speed=mph")
        )
        self.settings.write_text("[units]\nspeed=knots\n", encoding="utf-8")
        self.assertEqual(install_ops.with_speed_unit(SHIPPED, self.game, None), SHIPPED)

    def run_it(self, *names):
        out = io.StringIO()
        with (
            mock.patch.object(install_ops, "game_running", return_value=False),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(out),
        ):
            return install.main(["--patches-only", *names, "--game", str(self.game)])

    def test_on_its_own_without_the_cars(self):
        self.assertEqual(self.run_it("kmh"), 1)  # no plugin yet
        self.settings.parent.mkdir()
        self.settings.write_bytes(SHIPPED.encode())
        self.assertEqual(self.run_it("kmh"), 0)
        self.assertEqual(self.settings.read_bytes(), SHIPPED.replace("speed=game", "speed=kmh").encode())
        self.assertEqual(self.run_it("kmh", "mph"), 2)

    def test_the_menu(self):
        def chosen(*answers):
            with mock.patch("builtins.input", side_effect=answers), contextlib.redirect_stdout(io.StringIO()):
                return install.choose_options(install.build_parser())

        self.assertEqual(chosen(""), [])
        self.assertEqual(chosen("u", "u", ""), ["--speed-unit", "kmh"])
        self.assertEqual(chosen("m5", "1 2 3 4 6 7", ""), ["--patches-only", "kmh"])


class TextureBadge(unittest.TestCase):
    def test_cut_turned_and_lightened(self):
        atlas = np.zeros((16, 16, 4), np.uint8)
        atlas[4:6, 4:8] = (5, 5, 5, 255)
        atlas[4, 4] = (9, 9, 9, 255)
        with mock.patch("dsfforza.convert.forza_materials.AtlasCache") as cache:
            cache.return_value.get.return_value = (16, 16, atlas.tobytes())
            badge = gui_assets.texture_badge(Path("car"), "2,2,12,12 turn")
            light = gui_assets.texture_badge(Path("car"), "2,2,12,12 light")
        self.assertEqual(badge.shape, (2, 4, 4))
        self.assertEqual(tuple(badge[1, 3]), (9, 9, 9, 255))
        self.assertEqual(tuple(light[0, 0]), (*gui_assets.BADGE_INK, 255))


if __name__ == "__main__":
    unittest.main()
