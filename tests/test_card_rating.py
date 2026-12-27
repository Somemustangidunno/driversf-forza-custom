"""The rating on the garage pictures (build/card_rating.py) and the numbers it shows (tools/car_ratings.py)."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

from dsfforza.build import card_rating as R
from dsfforza.formats import dds

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import car_ratings


class CardRating(unittest.TestCase):
    def picture(self) -> bytes:
        return dds.dds_file(bytes([90, 60, 30, 255]) * (R.WIDTH * R.HEIGHT), R.WIDTH, R.HEIGHT, 1)

    def test_classes_and_levels_at_their_limits(self):
        got = [R.car_class(n)[0] for n in (100, 200, 201, 500, 501, 700, 701, 998, 999)]
        self.assertEqual(got, ["F", "F", "E", "B", "A", "S", "R3", "R1", "X"])
        speeds = (120, 175, 190, 205, 220, 249.9, 250)
        self.assertEqual([R.felony_level(v) for v in speeds], [1, 2, 3, 4, 5, 5, 6])

    def test_only_the_corner_changes(self):
        old = self.picture()
        new = R.stamp(old, 497, 3)
        self.assertEqual(len(new), len(old))
        self.assertNotEqual(new, old)
        x0, y0, x1, y1 = R.BOX
        (_, _, a), (_, _, b) = dds.decode_dds(old), dds.decode_dds(new)
        for y in range(R.HEIGHT):
            row = y * R.WIDTH * 4
            left, right = (row + x0 * 4, row + x1 * 4) if y0 <= y < y1 else (row, row)
            self.assertEqual(a[row:left], b[row:left])
            self.assertEqual(a[right : row + R.WIDTH * 4], b[right : row + R.WIDTH * 4])

    def test_installed_pictures_and_hard_links(self):
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder)
            speeds = game / R.topspeeds.OUT
            speeds.parent.mkdir(parents=True)
            speeds.write_text(R.topspeeds.render({}, {"FER_Enzo_02": 221.0}), encoding="utf-8")
            build = game / "build.dds"
            build.write_bytes(self.picture())
            for key in ("forza.fm4.FER_Enzo_02", "forza.fm4.NOT_ACar_99"):
                car = game / "dsfcars" / "cars" / key
                car.mkdir(parents=True)
                (car / "picture.dds").hardlink_to(build)
            self.assertEqual(R.stamp_installed(game), (1, ["forza.fm4.NOT_ACar_99"]))
            self.assertEqual(build.read_bytes(), self.picture())
            enzo = game / "dsfcars" / "cars" / "forza.fm4.FER_Enzo_02" / "picture.dds"
            self.assertEqual(enzo.read_bytes(), R.stamp(self.picture(), R.ratings()["fer_enzo_02"], 5))

    def test_display_number_is_linear_between_the_class_limits(self):
        classes = [(0.2, 200), (0.4, 300), (1.0, 999)]
        self.assertEqual([car_ratings.display(classes, v) for v in (0, 0.1, 0.2, 0.4, 1.0)], [100, 150, 200, 300, 999])
        self.assertAlmostEqual(car_ratings.display(classes, 0.3), 250)


if __name__ == "__main__":
    unittest.main()
