"""Hot Pursuit's cars (formats/nfs_car.py): the strips, the vertex layouts it tells apart, and the E7 where the game is installed."""

from __future__ import annotations

import struct
import unittest
from pathlib import Path

import numpy as np

from dsfforza.formats import nfs_car as N

GAME = Path("D:/SteamLibrary/steamapps/common/Need for Speed Hot Pursuit")


def vertices(vectors: int, boned: bool, sets: int, n: int = 40) -> bytes:
    out = b""
    for i in range(n):
        out += struct.pack("<4h", i, -i, 4096, 0x7FFF) + struct.pack("<3f", 0.6, 0.0, 0.8) * vectors
        out += bytes((8, 0, 3, i, 200, 0, i, 255 - i)) if boned else b""
        out += struct.pack("<2e", 0.25, 0.5) * sets
    return out


class NfsCar(unittest.TestCase):
    def test_layouts(self):
        for vectors in (1, 2, 3):
            for boned in (True, False):
                data = vertices(vectors, boned, 2)
                stride = len(data) // 40
                with self.subTest(vectors=vectors, boned=boned):
                    self.assertEqual(N._layout(data, 0, len(data), 40), (stride, 8 + 12 * vectors, boned))

    def test_strip_winding_starts_anew(self):
        strip = np.array([0, 1, 2, 3, 0xFFFF, 4, 5, 6, 7])
        self.assertEqual(N._triangles(strip).tolist(), [[0, 1, 2], [2, 1, 3], [4, 5, 6], [6, 5, 7]])

    @unittest.skipUnless((GAME / "VEHICLES").is_dir(), "needs Hot Pursuit (2010)")
    def test_the_e7(self):
        car = N.load(GAME, 383155)
        self.assertEqual([w.name for w in car.wheels], list(N.WHEELS))
        body, extra = (car.meshes(car.lods(m)[0]) for m in car.models)
        self.assertTrue(any(m.shader.endswith("_Livery") for m in body))
        self.assertTrue({2, 4, 6, 8} <= {int(p) for m in extra for p in m.parts})  # bumpers, boot lid, bonnet
        self.assertLess(max(abs(m.positions).max() for m in body), 3)


if __name__ == "__main__":
    unittest.main()
