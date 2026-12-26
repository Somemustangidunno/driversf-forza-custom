"""The real badge on a nameplate, and the name table's addition under it (the SFPD fork)."""

import unittest

from dsfforza.game import gui_assets as ga


class NameplateBadges(unittest.TestCase):
    def test_split_label(self):
        for name, want in (
            ("M3 (E92)", ("M3", "(E92)")),
            ("RAPTOR", ("RAPTOR", "")),
            ("#16 TEAM CADILLAC CTS-V (GT)", ("#16 TEAM CADILLAC CTS-V", "#16 (GT)")),
        ):
            self.assertEqual(ga.split_label(name), want)

    def test_line_fits_the_plate_box(self):
        badge = ga.Image(98, 34, bytes([255] * 98 * 34 * 4))
        self.assertIs(ga.badge_with_line(badge, ""), badge)
        out = ga.badge_with_line(badge, "Grand Cherokee (WK2)")
        self.assertTrue(out.w <= 98 and out.h <= 34)

    def test_table(self):
        table = ga.badge_table()
        self.assertGreater(len(table), 150)
        for media, (badge, _) in table.items():
            self.assertTrue(badge in ("auto", "-") or badge.isdigit(), media)


if __name__ == "__main__":
    unittest.main()
