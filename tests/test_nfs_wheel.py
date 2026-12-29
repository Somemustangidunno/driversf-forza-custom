"""The E7's steering wheel (convert/nfs_wheel.py): the frame a wheel is laid on."""

import unittest

import numpy as np

from dsfforza.convert import nfs_wheel


class WheelFrame(unittest.TestCase):
    def test_a_tilted_wheel_faces_the_driver(self):
        turn = np.linspace(0, 2 * np.pi, 40, endpoint=False)
        ring = np.concatenate(
            [np.stack([np.cos(turn) * r, np.sin(turn) * r, np.full(40, z)], 1) for r, z in ((0.18, 0.0), (0.15, 0.02))]
        )
        for tilt in (0.0, 0.35, 0.6):
            c, s = np.cos(tilt), np.sin(tilt)
            matrix = np.array([[1, 0, 0], [0, c, -s], [0, s, c]])
            _, axes = nfs_wheel._frame(ring @ matrix.T + (-0.36, 0.7, -0.4))
            self.assertTrue(np.allclose(axes @ axes.T, np.eye(3), atol=1e-6))
            self.assertTrue(np.allclose(axes[2], matrix[:, 2], atol=1e-3))  # (points to 0.1 mm)
            self.assertGreater(axes[0][0], 0.99)


if __name__ == "__main__":
    unittest.main()
