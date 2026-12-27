"""dsff install's Hot Pursuit cars: put back when the game has them, no police cars without --police, and a failure leaves the rest going."""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from dsfforza.build import car_manager, install, nfs_hp, port_batch


class HotPursuit(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.game = Path(folder.name)
        self.run_ = install.Run.__new__(install.Run)
        self.run_.game = self.game
        self.run_.args = SimpleNamespace(out=self.game / "out" / "build")
        self.run_.vanilla_archive = self.game / "dngvehicles.sp"
        self.run_.isos = []
        self.run_.reporter = SimpleNamespace(stage=lambda *_a: None)
        self.run_.summary = SimpleNamespace(notes=[])
        self.enterContext(mock.patch.object(install, "log"))

    def packages(self, *names):
        folder = self.run_.hot_pursuit_dir() / "packages"
        folder.mkdir(parents=True)
        for name in names:
            (folder / f"{name}.dsfcar").touch()

    def test_the_game_has_them(self):
        self.assertFalse(self.run_.had_hot_pursuit())
        (self.game / "dsfcars" / "cars" / "forza.hp.CAR_E7_13").mkdir(parents=True)
        self.assertTrue(self.run_.had_hot_pursuit())

    def test_police_cars_only_with_police(self):
        self.packages("forza.hp.CAR_E7_13", "police.hp.CAR_E7_13")
        for police, count in ((False, 1), (True, 2)):
            with mock.patch.object(car_manager, "main") as manager:
                said = self.run_.install_hot_pursuit(self.game, wanted=True, police=police)
            self.assertEqual(said, f" and {count} Hot Pursuit cars")
            self.assertEqual(len([a for a in manager.call_args[0][0] if a.endswith(".dsfcar")]), count)

    def test_the_stand_ins_go(self):
        cars = self.game / "dsfcars" / "cars"
        for key in (
            "forza.hp.FOR_ShelbyGT500Super_10",
            "supersnake.fm4.FOR_ShelbyGT500Super_10",
            "jack.fm4.FOR_ShelbyGT500SuperASP_10",
        ):
            (cars / key).mkdir(parents=True)
        with mock.patch.object(car_manager, "main") as manager:
            self.run_.drop_stand_ins(self.game)
        self.assertEqual(manager.call_args[0][0][3:], ["supersnake.fm4.FOR_ShelbyGT500Super_10"])

    def test_not_wanted_or_not_built(self):
        self.assertEqual(self.run_.install_hot_pursuit(self.game, wanted=False, police=True), "")
        self.assertIn("NOT", self.run_.install_hot_pursuit(self.game, wanted=True, police=True))

    def test_without_the_game_the_install_goes_on(self):
        with (
            mock.patch.object(nfs_hp, "game_folder", return_value=None),
            mock.patch("dsfforza.build.fm4_dlc.gamedb", return_value=None),
            mock.patch.dict("os.environ"),
        ):
            self.run_.build_hot_pursuit()
        self.assertIn("not in a Steam library", self.run_.summary.notes[0])

    def test_the_police_cars_have_a_pool_and_a_category(self):
        for media, (_, pool, category) in nfs_hp.POLICE.items():
            self.assertEqual(port_batch.police_pools()[media], pool)
            self.assertEqual(port_batch.police_categories()[media], category)


if __name__ == "__main__":
    unittest.main()
