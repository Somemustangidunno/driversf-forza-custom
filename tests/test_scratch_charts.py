"""The chassis' scratch UV1 on cars built without a host: no triangle across the atlas (the SFPD fork)."""

import unittest

import numpy as np

from dsfforza.convert.damage import mesh_fields as mf

LO, HI = (-1.0, 0.0, -2.0), (1.0, 1.2, 2.0)


class ScratchCharts(unittest.TestCase):
    def test_charts_follow_the_synthesized_uv1(self):
        pos = np.array([[0.9, 0.3, 0.0], [-0.9, 0.3, 0.0], [0.0, 1.2, 0.0], [0.9, 0.3, 1.0]])
        nrm = np.array([[1.0, 0, 0], [-1.0, 0, 0], [0, 1.0, 0], [1.0, 0, 0]])
        roles = np.full(4, mf.CHASSIS_ROLE)
        uv = mf.synthesize_decal_uv1(pos, nrm, roles, (LO, HI))
        lit = np.array([False, False, False, True])
        self.assertEqual(mf.chassis_charts(uv, nrm, lit).tolist(), [mf.CHART_LEFT, mf.CHART_RIGHT, mf.CHART_CLEAN, -1])

    def test_a_corner_can_join_its_neighbours_strip(self):
        pos = np.array([[0.9, 0.3, 0.0], [0.8, 0.5, 0.1]])
        uv = mf.chassis_side_uv1(pos, np.array([True, True]), LO, HI)
        self.assertLess(np.abs(uv[0] - uv[1]).max(), 0.1)


if __name__ == "__main__":
    unittest.main()
