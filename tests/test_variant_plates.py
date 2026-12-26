"""The Super Snakes' nameplates: without the generation, short enough for the game's 40 letters."""

import unittest

from dsfforza.convert import variants


class Plates(unittest.TestCase):
    MODEL = "SHELBY GT500 (S-197 FACELIFT)"

    def test_variants(self):
        for variant, want in (
            ("supersnake", "SHELBY GT500 SUPER SNAKE"),
            ("jack", "SHELBY GT500 SUPER SNAKE BAD ASP"),
        ):
            name = variants.plate_model({"variant": {"id": variant}}, self.MODEL)
            self.assertEqual(name, want)
            self.assertLessEqual(len(name), 40)

    def test_the_cop_and_other_cars(self):
        self.assertEqual(
            variants.plate_model({"name": "Ford Shelby GT500 Super Snake (2010)"}, self.MODEL),
            "SHELBY GT500 SUPER SNAKE",
        )
        self.assertEqual(variants.plate_model({"name": "BMW"}, "M3 (E30)"), "M3 (E30)")


if __name__ == "__main__":
    unittest.main()
