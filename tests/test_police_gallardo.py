"""The custom Gallardos' police versions: the lamps the bar takes, the texture's cells, the pursuit pool."""

import unittest

import numpy as np

from dsfforza.build import port_batch
from dsfforza.convert import police
from dsfforza.custom import police_gallardo as pg


class PoliceGallardo(unittest.TestCase):
    def test_every_module_has_a_lamp_and_no_lens_stays_on_one_given_away(self):
        lamps = pg.siren_lamps()
        self.assertEqual(set(lamps["light"]), set(range(len(police.SIREN_SPECS))))
        given = set(lamps["light"].values())
        self.assertEqual(len(given), len(police.SIREN_SPECS))
        self.assertEqual(given, set(lamps["moved"]))
        self.assertFalse(given & {new for new in lamps["moved"].values() if new is not None})

    def test_the_doors_keep_the_lines_of_the_paint_mask(self):
        mask = np.zeros((1024, 1024, 4), np.uint8)
        mask[..., 2] = 255
        mask[512:515, :, 2] = 0
        palette = pg.Palette((1024, 1024, mask.tobytes()))
        u, v = palette.door(np.array([[0.5, 513.5 / 1024]]))[0]
        self.assertEqual(tuple(palette.image[int(v * pg.SIZE), int(u * pg.SIZE), :3]), police.BLACK)
        u, v = palette.door(np.array([[0.5, 0.25]]))[0]
        self.assertEqual(tuple(palette.image[int(v * pg.SIZE), int(u * pg.SIZE), :3]), pg.WHITE)

    def test_a_flat_colour_has_a_cell_above_the_doors(self):
        palette = pg.Palette((8, 8, bytes(8 * 8 * 4)))
        u, v = palette.flat((10, 20, 30), glow=True)
        self.assertLess(v * pg.SIZE, pg.ART)
        self.assertEqual(tuple(palette.image[int(v * pg.SIZE), int(u * pg.SIZE)]), (10, 20, 30, pg.GLOW))
        self.assertEqual(palette.flat((10, 20, 30), glow=True), (u, v))

    def test_they_are_interceptors(self):
        self.assertEqual(port_batch.police_pools()["lam_gallardolp5604_08"], "interceptor")
        self.assertEqual(port_batch.police_categories()["lam_gallardolp5502vb_09"], "super")


if __name__ == "__main__":
    unittest.main()
