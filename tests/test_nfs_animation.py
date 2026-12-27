"""Hot Pursuit's clips (formats/nfs_animation.py)."""

from __future__ import annotations

import struct
import unittest

import numpy as np

from dsfforza.formats import nfs_animation as A
from dsfforza.formats import nfs_car

REST = 0xDFF7FDFF


def _turned(degrees: float) -> int:
    x = round(np.sin(np.radians(degrees / 2)) * 511 * np.sqrt(2)) + 511
    return 3 << 30 | x << 20 | 511 << 10 | 511


def _car(degrees: float, lift: float) -> nfs_car.Car:
    """Two bones: the root and a wing 2 m behind it that turns about x and rises, over 2 frames a second apart."""
    bones = struct.pack("<4f4i", 0, 0, 0, 0, -1, -1, 1, 0) + struct.pack("<4f4i", 0, 1, -2, 0, 0, -1, -1, 1)
    body = np.zeros((3, 4), "<f4").tobytes()  # frames + 1
    body += np.array([[0, 0, 0, 0], [0, lift, 0, 0]], "<f4").tobytes() + np.ones((2, 4), "<f4").tobytes()
    body += bytes([255, 0]) + bytes(14) + struct.pack("<4I", REST, REST, REST, _turned(degrees))
    clip = struct.pack("<8If3I", 2, 2, 1, 0, 8, 16, 0, 48 + len(body), 1.0, 1, 0, 0) + body
    data = struct.pack("<2H", 2, 1).ljust(0x50, b"\0") + struct.pack("<4I", 0x60, 0, 0, 0) + clip
    skeleton = struct.pack("<4I", 16, 0, 0, 2) + bones
    resources = {1: nfs_car.Resource(1, A.SKELETON, [skeleton]), 2: nfs_car.Resource(2, A.CLIP, [data])}
    return nfs_car.Car(resources, [], [], {})


class NfsAnimation(unittest.TestCase):
    def test_a_wing_turns_about_its_own_place_and_rises(self):
        found = A.spoiler(_car(90, 0.1))
        self.assertEqual((sorted(found.raising), found.braking), ([1], {}))
        clip = found.raising[1]
        self.assertTrue(np.allclose(found.skeleton.pose(clip, 0)[1], np.eye(4), atol=1e-3))
        edge = found.skeleton.pose(clip, clip.seconds)[1] @ (0, 1, -2.5, 1)  # half a metre behind the hinge
        np.testing.assert_allclose(edge[:3], (0, 1.6, -2), atol=2e-3)

    def test_what_ends_where_it_starts_is_no_spoiler(self):
        self.assertIsNone(A.spoiler(_car(0, 0)))

    def test_the_left_out_component(self):
        got = A.rotations(np.array([0 << 30 | 511 << 20 | 511 << 10 | 511, REST], "<u4"))
        np.testing.assert_allclose(got, [[1, 0, 0, 0], [0, 0, 0, 1]])


if __name__ == "__main__":
    unittest.main()
