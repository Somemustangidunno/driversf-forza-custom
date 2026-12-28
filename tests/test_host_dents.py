"""The dents a car takes from the game's car nearest to it (dsfforza.convert.damage.host_dents)."""

import unittest

import numpy as np

from dsfforza.convert.damage.host_dents import HostDents


def _skin(moved):
    """A flat skin of two triangles, 2 m by 2 m at x = 1, whose corners are crushed by `moved` (4, 3)."""
    c = np.array([[1, -1, -1], [1, 1, -1], [1, 1, 1], [1, -1, 1]], float)
    faces = [[0, 1, 2], [0, 2, 3]]
    return c[faces], np.asarray(moved, float)[faces]


class HostDentsTest(unittest.TestCase):
    def setUp(self):
        self.moved = np.array([[0, 0, 0], [-0.1, 0, 0], [-0.3, 0, 0], [0, 0, 0]])
        self.dents = HostDents(np.full(3, -1.0), np.full(3, 1.0), {"body": _skin(self.moved)})

    def test_corners_and_scale(self):
        got = self.dents.crush(38, np.array([[1, 1, 1], [1, 1, -1], [1, -1, 1]], float), (-1, -1, -1), (1, 1, 1))
        np.testing.assert_allclose(got, self.moved[[2, 1, 3]], atol=0.02)
        wide = self.dents.crush(
            31, np.array([[2, 1, 1]], float), (-2, -1, -1), (2, 1, 1)
        )  # a car twice as wide: dents twice as deep
        np.testing.assert_allclose(wide, [[-0.6, 0, 0]], atol=0.04)

    def test_points_off_the_skin_go_with_it(self):
        skin = self.dents.crush(38, np.array([[1, 0.5, 0.5]], float), (-1, -1, -1), (1, 1, 1))
        behind = self.dents.crush(38, np.array([[0.9, 0.5, 0.5]], float), (-1, -1, -1), (1, 1, 1))
        np.testing.assert_allclose(behind, skin, atol=0.03)

    def test_roles(self):
        self.assertIsNone(self.dents.crush(8, np.zeros((1, 3)), (-1, -1, -1), (1, 1, 1)))  # glass
        self.assertIsNotNone(
            self.dents.crush(35, np.zeros((1, 3)), (-1, -1, -1), (1, 1, 1))
        )  # a host without a bumper of its own: its body's


if __name__ == "__main__":
    unittest.main()
