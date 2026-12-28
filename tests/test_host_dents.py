"""The dents a car takes from the game's car nearest to it (dsfforza.convert.damage.host_dents)."""

import unittest

import numpy as np

from dsfforza.convert.damage.host_dents import HostDents
from dsfforza.convert.damage.parts import crumbs, skin_under


def _skin(moved):
    """A flat skin of two triangles, 2 m by 2 m at x = 1, whose corners are crushed by `moved` (4, 3)."""
    c = np.array([[1, -1, -1], [1, 1, -1], [1, 1, 1], [1, -1, 1]], float)
    faces = [[0, 1, 2], [0, 2, 3]]
    return c[faces], np.asarray(moved, float)[faces]


class HostDentsTest(unittest.TestCase):
    def setUp(self):
        self.moved = np.array([[0, 0, 0], [-0.1, 0, 0], [-0.3, 0, 0], [0, 0, 0]])
        self.dents = HostDents(np.full(3, -1.0), np.full(3, 1.0), {"body": _skin(self.moved)}, {})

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

    def test_role_of_the_nearest_skin(self):
        tris, _ = _skin(self.moved)
        dents = HostDents(
            self.dents.lo,
            self.dents.hi,
            {},
            {},
            (np.concatenate([tris, tris * [-1, 1, 1]]), np.array([31, 31, 32, 32])),
        )
        self.assertEqual(dents.roles_at(tris * [1.8, 0.5, 0.5], (-2, -1, -1), (2, 1, 1)).tolist(), [31, 31])
        self.assertEqual(dents.roles_at(tris * [-1.8, 0.5, 0.5], (-2, -1, -1), (2, 1, 1)).tolist(), [32, 32])

    def test_crumb_goes_with_the_door_around_it(self):
        # a 0.3 m square of a door with a 0.1 m hole, and the hole's own piece
        ring = [(x, y) for x, y in ((0, 0), (3, 0), (3, 3), (0, 3), (1, 1), (2, 1), (2, 2), (1, 2))]
        points = np.array([[1, x / 10, y / 10] for x, y in ring + ring[4:]], float)
        faces = [
            [0, 1, 5],
            [0, 5, 4],
            [1, 2, 6],
            [1, 6, 5],
            [2, 3, 7],
            [2, 7, 6],
            [3, 0, 4],
            [3, 4, 7],
            [8, 9, 10],
            [8, 10, 11],
        ]
        door, chassis = (1, 1), (0, 0)
        labels = [door] * 8 + [chassis] * 2
        got = crumbs(labels, points, np.array(faces), [0] * 8 + [1] * 2, chassis, {door})
        self.assertEqual(got, {8: door, 9: door})
        self.assertEqual(crumbs(labels, points, np.array(faces), [0] * 8 + [1] * 2, chassis, set()), {})

    def test_skin_under_a_badge(self):
        tris, _ = _skin(self.moved)
        hits, shares = skin_under(
            np.array([[1.01, 0.5, -0.5], [-1.01, 0.5, -0.5], [1.01, 3, 0]]), np.concatenate([tris * [0.97, 1, 1], tris])
        )
        self.assertEqual(hits.tolist(), [2, -1, -1])
        np.testing.assert_allclose(shares[0] @ tris[0], [1, 0.5, -0.5])


if __name__ == "__main__":
    unittest.main()
