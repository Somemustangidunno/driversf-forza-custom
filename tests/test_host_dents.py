"""The dents a car takes from the game's car nearest to it (dsfforza.convert.damage.host_dents)."""

import unittest

import numpy as np

from dsfforza.convert.damage.hierarchy_gen import Box, _host_part, _host_votes
from dsfforza.convert.damage.host_dents import HostDents
from dsfforza.convert.damage.parts import border_shares, crumbs, inside_panel, on_panel, skin_under, within_reach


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

    def test_a_door_takes_all_its_pieces(self):
        def piece(z0, z1, y0, y1, x=1.0):
            pts = np.array([[x, y0, z0], [x, y1, z0], [x, y1, z1], [x, y0, z0], [x, y1, z1], [x, y0, z1]], float)
            return pts, Box((x, y0, z0), (x, y1, z1)), (z1 - z0) * (y1 - y0)

        # the door's upper half, its lower half, the sill (longer than the door), a piece that touches nothing
        comps = [piece(0, 1, 0.4, 0.8), piece(0, 1, 0.0, 0.4), piece(-0.5, 1.5, -0.2, 0.0), piece(0.2, 0.8, 1.2, 1.5)]
        votes = [(np.full(2, r), np.full(2, a / 2)) for r, (_, _, a) in zip((31, 38, 38, 38), comps, strict=True)]
        used = set()
        _, pts, box = _host_part(comps, votes, 31, used)
        self.assertEqual((used, len(pts), box.lo[1], box.hi[1]), ({0, 1}, 12, 0.0, 0.8))

    def test_a_vans_side_is_no_door(self):
        class Host:
            def roles_at(self, tris, lo, hi):
                return np.where(tris.mean(1)[:, 2] > 0, 31, 54)

        def strip(*z):
            pts = np.concatenate([[[1, 0, a], [1, 1, a], [1, 0, a + 0.1]] for a in z]).astype(float)
            return pts, None, 0.1

        votes = _host_votes([strip(-0.4, -0.3, -0.2), strip(-0.3, 0.1, 0.2)], (Host(), None, None), 2)
        self.assertEqual([r.tolist() for r, _ in votes], [[54, 54, 54], [31, 31, 31]])

    def test_a_handle_on_the_door(self):
        tris, _ = _skin(self.moved)
        handle = tris * [0, 0.05, 0.05] + [1.01, 0, 0]
        points = np.concatenate([tris, handle, handle + [0, 3, 0]]).reshape(-1, 3)
        door, chassis = (1, 1), (0, 0)
        labels, comps = [door] * 2 + [chassis] * 4, np.array([0, 0, 1, 1, 2, 2])
        self.assertEqual(
            on_panel(labels, {}, points, np.arange(18).reshape(-1, 3), comps, chassis, {door}), {2: door, 3: door}
        )

    def test_within_reach(self):
        rng = np.random.default_rng(3)
        for shift in (0.5, 0.9, 1.0, 1.01, 1.02, 1.04, 1.2):
            a, b = rng.random((400, 3)), rng.random((300, 3)) + [shift, 0, 0]
            least = np.linalg.norm(a[:, None] - b[None], axis=2).min()
            self.assertEqual(within_reach(a, b, 0.03), bool(least <= 0.03), shift)
        self.assertFalse(within_reach(np.empty((0, 3)), np.zeros((1, 3)), 0.03))

    def test_border_shares(self):
        points = np.array([[x / 100, 0, 0] for x in (0, 2, 4, 8, 20)], float)
        got = border_shares(points, np.array([[0, 0, 0], [5, 5, 5]], float), 0.08)
        np.testing.assert_allclose(got, [0, 0.15625, 0.5, 1, 1])
        np.testing.assert_allclose(border_shares(points, np.empty((0, 3)), 0.08), np.ones(5))

    def test_the_piece_round_a_handle(self):
        def square(y0, y1, z0, z1):
            return [[[1, y0, z0], [1, y1, z0], [1, y1, z1]], [[1, y0, z0], [1, y1, z1], [1, y0, z1]]]

        # a door, the piece at its rear edge that touches it, one beyond the shut line
        points = np.array(square(0, 1, 0, 1) + square(1, 1.01, 0.1, 0.3) + square(0.2, 0.4, 1.05, 1.2), float).reshape(
            -1, 3
        )
        points = np.concatenate(
            [points, np.array([[1, 1, 0.1], [1, 1, 0.3], [1, 0.9, 0.1]], float)]
        )  # (the door's own edge there)
        door, chassis = (1, 1), (0, 0)
        labels, comps = [door] * 2 + [chassis] * 4 + [door], np.array([0, 0, 1, 1, 2, 2, 3])
        self.assertEqual(
            inside_panel(labels, points, np.arange(21).reshape(-1, 3), comps, chassis, {door}), {2: door, 3: door}
        )


if __name__ == "__main__":
    unittest.main()
