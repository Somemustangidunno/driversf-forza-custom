"""A maker's logo drawn for the badge (assets/maker_logos) takes the place of the games' own."""

import unittest

from dsfforza.build import package
from dsfforza.game import gui_assets as gui


class DrawnLogo(unittest.TestCase):
    def test_bugatti_is_drawn_and_needs_no_disc(self):
        logo = gui.logo_image(None, "Bugatti")
        self.assertEqual(logo.array().tobytes(), gui.logo_image(None, "BUGATTI").array().tobytes())
        badge = gui.badge_glyph(logo)
        self.assertLessEqual(badge.w, 98)
        self.assertTrue((badge.array()[[0, -1], :, 3] < 128).all())  # nothing cut off at the edge

    def test_other_makers_have_none(self):
        self.assertIsNone(gui.drawn_logo("Ferrari"))

    def test_it_is_in_the_release(self):
        name = "assets/maker_logos/bugatti.png"
        self.assertIn(name, package.select([*package.FILES, name]))


if __name__ == "__main__":
    unittest.main()
