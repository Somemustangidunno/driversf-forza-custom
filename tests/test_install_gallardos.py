"""dsff install's custom Gallardos: a game that has them gets them built again, and a build that can't be done leaves the rest going."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from dsfforza.build import install
from dsfforza.custom import gallardo


class Gallardos(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.game = Path(folder.name)
        self.run_ = install.Run.__new__(install.Run)
        self.run_.game = self.game
        self.run_.args = SimpleNamespace(out=self.game / "out" / "build")
        self.run_.vanilla_archive = self.game / "dngvehicles.sp"
        self.run_.reporter = SimpleNamespace(stage=lambda *_a: None)
        self.run_.summary = SimpleNamespace(notes=[])

    def test_the_game_has_them(self):
        self.assertFalse(self.run_.had_gallardos())
        (self.game / "dsfcars" / "cars" / "forza.dsf.LAM_GallardoLP5604_08").mkdir(parents=True)
        self.assertTrue(self.run_.had_gallardos())

    def test_a_missing_disc_does_not_stop_the_install(self):
        with (
            mock.patch.object(gallardo, "build", side_effect=SystemExit("LAM_GallardoLP570_11: not in the gamedb")),
            mock.patch("dsfforza.game.game_paths.vanilla", side_effect=lambda path, **_: path),
            mock.patch.object(install, "log"),
            mock.patch.dict("os.environ"),
        ):
            self.run_.build_gallardos()
        self.assertIn("were not built", self.run_.summary.notes[0])


if __name__ == "__main__":
    unittest.main()
