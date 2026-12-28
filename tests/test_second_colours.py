"""A car's second colour chosen for each paint (stripes.SECOND_COLOURS): one palette entry for each pair."""

import sqlite3
import tempfile
import unittest
from pathlib import Path

from dsfforza.convert import paint, stripes


class SecondColours(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Path(self.tmp.name) / "gamedb.slt"
        db = sqlite3.connect(self.db)
        db.execute("CREATE TABLE Data_Car (Id, MediaName)")
        db.execute("CREATE TABLE Combo_Colors (Ordinal, Sequence, RGB, Metallic, ColorClassId)")
        db.execute("CREATE TABLE List_ColorClass (ColorClassId, ColorClass)")
        db.execute("INSERT INTO Data_Car VALUES (1, 'SMA_fortwo_12')")
        db.executemany(
            "INSERT INTO Combo_Colors VALUES (1, ?, ?, 0, 1)",
            [(1, 0xBF190F), (2, 0xBF190F), (3, 0xEDF2F5), (4, 0x212121)],
        )
        db.commit()
        db.close()

    def tearDown(self):
        self.tmp.cleanup()

    def test_a_bright_paint_comes_with_both_and_repeats_with_none(self):
        pairs = stripes.second_colours(self.db, "SMA_fortwo_12")
        colours = paint.forza_colours(self.db, "SMA_fortwo_12", None, pairs)
        light = [(c.sequence, sum(c.stripe) > 382) for c in colours]
        self.assertEqual(light, [(1, True), (1, False), (3, False), (4, True)])
        self.assertTrue(all(c.striped for c in colours))

    def test_other_cars_have_none(self):
        self.assertIsNone(stripes.second_colours(self.db, "LEX_ISF_09"))


if __name__ == "__main__":
    unittest.main()
