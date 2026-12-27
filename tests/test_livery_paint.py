"""A race livery's paint-through texels, and the cut of a cabin's roof (the SFPD fork)."""

import unittest
from pathlib import Path

import numpy as np

from dsfforza.convert import dsf_materials, nfs_hp
from dsfforza.convert import forza_materials as fm
from dsfforza.formats import nfs_car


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


class HotPursuit(unittest.TestCase):
    def test_lamps_by_the_maps_channels(self):
        """Green shines at the front, red and yellow at the back, blue reverses, and nothing is a lamp in the middle of the car."""
        lit = np.array([[0, 200, 0], [200, 190, 0], [180, 0, 0], [20, 20, 200], [0, 200, 0], [0, 5, 0]])
        z = np.array([1.9, -2.0, -2.0, -2.0, 0.2, 1.9])
        self.assertEqual(nfs_hp.lamp_kinds(lit, z).tolist(), ["head", "tail", "tail", "reverse", "", ""])

    def test_a_grille_is_cut_at_its_blocks(self):
        """Every piece of a repeated pattern lies on one block, and the pieces have the mesh's area."""
        uvs = np.array([[[0, 0]], [[7, 0]], [[0, 5]]], float)
        places = np.array([[0, 0, 0], [7, 0, 0], [0, 5, 0]], float)
        zeros = np.zeros((3, 2))
        mesh = nfs_car.Mesh(
            1,
            "",
            places,
            np.tile([0.0, 0, 1], (3, 1)),
            uvs,
            zeros,
            zeros,
            np.zeros(3, int),
            np.zeros(3),
            np.array([[0, 1, 2]]),
        )
        cut = nfs_hp._in_blocks(mesh, 0)
        block = cut.uvs[:, 0][cut.triangles] / nfs_hp.GRILLE_BLOCK
        block = block - np.floor(block.mean(1))[:, None]
        self.assertTrue((block > -1e-9).all() and (block < 1 + 1e-9).all())
        p = cut.positions[cut.triangles]
        self.assertAlmostEqual(np.linalg.norm(np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]), axis=1).sum() / 2, 17.5)


if __name__ == "__main__":
    unittest.main()
