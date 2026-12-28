"""Forza's flat badges stand clear of the paint and of each other (dsfforza.convert.badge_lift)."""

import unittest

import numpy as np

from dsfforza.convert import badge_lift
from dsfforza.formats.carbin import Section, Vertex, pool_arrays

UP = (0.0, 0.0, 1.0)


def square(z: float, size: float = 0.1) -> np.ndarray:
    a, b, c, d = (np.array([x * size, y * size, z]) for x, y in ((-1, -1), (1, -1), (1, 1), (-1, 1)))
    return np.array([[a, b, c], [a, c, d]])


class Sub:
    lod = 1

    def __init__(self, material: str, first: int):
        self.material, self._tris = material, np.arange(first, first + 6).reshape(-1, 3)

    def tri_array(self):
        return self._tris


def section(*layers) -> Section:
    points = np.concatenate([square(z, size).reshape(-1, 3) for _, z, size in layers])
    pool = [Vertex(tuple(p), (0.0, 0.0), (0.0, 0.0), UP) for p in points.tolist()]
    subs = [Sub(material, 6 * n) for n, (material, _, _) in enumerate(layers)]
    return Section("trunk", (0, 0, 0), (0, 0, 0), (0, 0, 0), lod_vertices=pool, subsections=subs)


class BadgeLift(unittest.TestCase):
    def heights(self, *layers):
        body, count = badge_lift.lift([section(*layers)], {1})
        return [round(1000 * float(z), 3) for z in pool_arrays(body[0].lod_vertices)[0][::6, 2]], count

    def test_patch_over_an_emblem_and_another_patch(self):
        self.assertEqual(
            self.heights(("body", 0.0, 1.0), ("emblem", 0.001, 0.12), ("badge", 0.0019, 0.1)), ([0.0, 1.0, 3.0], 1)
        )
        self.assertEqual(
            self.heights(("body", 0.0, 1.0), ("badge", 0.0015, 0.1), ("badge", 0.0006, 0.12)), ([0.0, 4.0, 2.0], 2)
        )

    def test_behind_solid_letters(self):
        self.assertEqual(
            self.heights(("body", 0.0, 1.0), ("emblem", 0.0018, 0.05), ("badge", 0.0006, 0.1)), ([0.0, 1.8, 0.6], 0)
        )

    def test_clear_already(self):
        self.assertEqual(self.heights(("body", 0.0, 1.0), ("badge", 0.004, 0.1)), ([0.0, 4.0], 0))

    def test_let_into_the_panel(self):
        self.assertEqual(self.heights(("body", 0.0, 1.0), ("badge", -0.01, 0.1)), ([0.0, -10.0], 0))

    def test_artwork_over_a_panel(self):
        self.assertEqual(self.heights(("body", 0.0, 1.0), ("badge", 0.0006, 0.5)), ([0.0, 0.6], 0))

    def test_wound_the_other_way(self):
        least, _, normal = badge_lift._over(square(0.0006)[:, ::-1], square(0.0, 1.0), UP)
        self.assertAlmostEqual(least, 0.0006, 6)
        np.testing.assert_allclose(normal, UP)


if __name__ == "__main__":
    unittest.main()
