"""A race livery's paint-through texels, and the cut of a cabin's roof (the SFPD fork)."""

import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import numpy as np

from dsfforza.convert import decals, dsf_materials, nfs_hp, nfs_lamps
from dsfforza.convert import forza_materials as fm
from dsfforza.custom import gallardo
from dsfforza.formats import nfs_car, vehicle_mesh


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
        shine = nfs_lamps.split_map(lit, z)
        # 5 of 255 is the front's faint edge, nothing one sees
        self.assertEqual(
            {k: (v > 0.01).nonzero()[0].tolist() for k, v in shine.items()},
            {"head": [0], "tail": [1, 2], "reverse": [3]},
        )
        self.assertEqual([shine["head"][0], shine["tail"][1], shine["reverse"][3]], [1, 1, 1])

    def test_a_panels_own_colour(self):
        """The last colour of a material's constants; the one before it where that is plain black (a black panel's shade); none if there is none."""

        def constant(*floats):
            block = np.array(floats, "<f4").tobytes()
            resource = SimpleNamespace(imports=[(0, 0)], blocks=[block])
            return nfs_hp.Source.constant(SimpleNamespace(car=SimpleNamespace(resources={7: resource})), 7)

        self.assertEqual(constant(9, 9, 9, 9, 0, 0, 0, 1, 1, 0, 0, 1), (255, 0, 0))
        black = constant(9, 9, 9, 9, 0.01, 0.01, 0.01, 1, 0, 0, 0, 1)
        self.assertTrue(black is not None and 0 < max(black) < 40)
        self.assertIsNone(constant(9, 9, 9, 9, 0, 0, 0, 1, 0, 0, 0, 1))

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


class PoliceInk(unittest.TestCase):
    def test_light_pictures_on_the_paint_go(self):
        """A stripe over the paint goes, a dark mesh on it and what no paint shows stay."""
        image = np.zeros((32, 32, 4), np.uint8)
        image[4:8], image[12:16], image[24:28] = (240, 240, 240, 255), (10, 10, 10, 255), (240, 240, 240, 255)
        corners = np.array([[[0, 0], [1, 0], [1, 0.625]], [[0, 0], [1, 0.625], [0, 0.625]]])  # the paint: rows 0 to 19
        sub = SimpleNamespace(lod=0, material="body", indices=[0])
        with mock.patch.object(decals, "source_uv", return_value=corners):
            out = decals._without_light_ink(image, [SimpleNamespace(subsections=[sub])], {0})
        self.assertFalse(out[4:8, 2:-2, 3].any())
        self.assertTrue(out[12:16, :, 3].all() and out[24:28, :, 3].all())


class PlateHolder(unittest.TestCase):
    def test_only_what_lies_in_the_plates_box(self):
        """The board behind the plate goes with it; the bumper round it, which reaches further, stays."""
        plate = [(-0.15, 0.4, 2.0), (0.15, 0.4, 2.0), (0.15, 0.5, 2.0)]
        board = [(-0.16, 0.39, 1.99), (0.16, 0.39, 1.99), (0.16, 0.51, 1.99)]
        bumper = [(-0.9, 0.3, 1.98), (0.1, 0.45, 1.98), (0.1, 0.5, 1.98)]
        data = (np.array(plate + board + bumper) * 4096).round().astype("<i2").tobytes()
        code = next(c for c, (fmt, _) in vehicle_mesh.COMPONENT_TYPES.items() if fmt == "h")
        buffers = {b"v": ([SimpleNamespace(type=code, offset=0)], 6, 9, None)}
        subs = [(b"m", b"v", 0, b"i", 3 * k, 3) for k in range(3)]
        with mock.patch.object(gallardo.clone_vehicle, "read_leaf", return_value=data):
            holder = gallardo._plate_holder(
                buffers, {b"i": np.arange(9, dtype="<u2").tobytes()}, subs, {b"v": {0, 1, 2}}, None
            )
        self.assertEqual(holder, {b"v": {0, 1, 2, 3, 4, 5}})


if __name__ == "__main__":
    unittest.main()
