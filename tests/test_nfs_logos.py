"""Hot Pursuit's model logos on the nameplates (game/nfs_logos.py)."""

import struct
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from dsfforza.formats import nfs_car
from dsfforza.game import gui_assets, nfs_logos


def _texture(number: int, rgba: np.ndarray) -> nfs_car.Resource:
    h, w = rgba.shape[:2]
    head = bytes(12) + nfs_logos.BGRA + struct.pack("<2H", w, h) + bytes(12)
    return nfs_car.Resource(0x10000000000000 | number, nfs_car.TEXTURE, [head, rgba[..., [2, 1, 0, 3]].tobytes()])


class NfsLogos(unittest.TestCase):
    def plate(self, media: str, model: str, *words: tuple[int, int]):
        rgba = np.zeros((128, 512, 4), np.uint8)
        for x0, x1 in words:
            rgba[50:80, x0:x1] = (200, 10, 20, 255)
        with tempfile.TemporaryDirectory() as folder:
            game = Path(folder)
            (game / "UI" / "IMAGES" / "CARSELECT").mkdir(parents=True)
            (game / "UI" / "IMAGES" / "CARSELECT" / "RACERTIER1.BNDL").touch()
            nfs_logos._logos.cache_clear()
            with (
                mock.patch("dsfforza.build.nfs_hp.game_folder", return_value=game),
                mock.patch.object(nfs_car, "read", return_value=[_texture(nfs_logos.table()[media.lower()][0], rgba)]),
            ):
                return nfs_logos.nameplate(media, model)

    def test_a_logo_fills_the_plate_with_its_colours(self):
        plate = self.plate("KOE_CCXR_09", "CCX-R EDITION", (100, 200))
        self.assertEqual((plate.w, plate.h, plate.kind), (98, 29, "plate"))
        self.assertEqual(tuple(plate.array()[10, 40]), (200, 10, 20, 255))

    def test_a_long_one_goes_on_two_lines(self):
        plate = self.plate("POR_Panamera_10", "PANAMERA TURBO", (0, 250), (270, 512))
        self.assertGreater(plate.h, 2 * nfs_logos.LEAST_HEIGHT)
        self.assertLessEqual(plate.h, gui_assets.EMBLEM_PLATE_BOX[1])

    def test_without_the_game_or_a_logo(self):
        with mock.patch("dsfforza.build.nfs_hp.game_folder", return_value=None):
            self.assertIsNone(nfs_logos.nameplate("KOE_CCXR_09", "CCX-R EDITION"))
        self.assertIsNone(nfs_logos.nameplate("VW_Beetle_04", "BEETLE"))

    def tearDown(self):
        nfs_logos._logos.cache_clear()


if __name__ == "__main__":
    unittest.main()
