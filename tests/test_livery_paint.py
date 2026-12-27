"""A race livery's paint-through texels, and the cut of a cabin's roof (the SFPD fork)."""

import unittest
from pathlib import Path

import numpy as np

from dsfforza.convert import dsf_materials, nfs_hp
from dsfforza.convert import forza_materials as fm


class PaintThrough(unittest.TestCase):
    def test_every_way_gives_the_livery_its_paint(self):
        """White at alpha 0 is where the car's paint shows: all three converters, the native one too, write the paint there."""
        texels = np.full((16, 16, 4), (255, 255, 255, 0), np.uint8)
        region = dsf_materials.Region(fm.NODAMAGE, (0, 0, 16, 16), size=(16, 16))
        for paint, rgb in (((255, 253, 251), (255, 253, 251)), (None, dsf_materials.DEFAULT_PLAIN[:3])):
            t = dsf_materials.Texturing(Path(), paint_through=paint)
            self.assertEqual(t._convert_texel(fm.NODAMAGE, 255, 255, 255, 0)[:3], rgb)
            self.assertEqual(tuple(t._convert_texels_batch(fm.NODAMAGE, texels)[0, 0, :3]), rgb)
            block, _ = t._render_block(fm.NODAMAGE, region, 1.0, texels)
            self.assertEqual(tuple(int(v) for v in np.asarray(block)[4, 4, :3]), rgb)


class Split(unittest.TestCase):
    def test_a_triangle_is_cut_at_the_plane(self):
        """Both parts together have the triangle's area, each on its side; a triangle on one side stays whole."""

        def area(t):
            return np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1).sum() / 2

        triangles = np.array([[[0, 0, -1], [1, 0, -1], [0, 0, 3]], [[0, 0, 1], [1, 0, 1], [0, 0, 2]]], float)
        under, over = nfs_hp._split(triangles, 2, 0.5)
        self.assertLessEqual(under[..., 2].max(), 0.5 + 1e-9)
        self.assertGreaterEqual(over[..., 2].min(), 0.5 - 1e-9)
        self.assertAlmostEqual(area(under) + area(over), area(triangles))
        self.assertTrue(any(np.array_equal(t, triangles[1]) for t in over))


if __name__ == "__main__":
    unittest.main()
