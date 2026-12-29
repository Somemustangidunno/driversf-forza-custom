"""Xbox One (Horizon 2) textures and factory colours."""

import struct
import unittest

import numpy as np

from dsfforza.convert import fh4
from dsfforza.formats import durango


def swatchbin(width, height, word, flags, body):
    head = bytearray(durango.HEADER)
    head[:6], head[16:20], head[40:44] = b"burG\x01\x00", b"BCXT", b"HCXT"
    head[48:64] = bytes(range(16))
    struct.pack_into("<HH", head, 64, width, height)
    struct.pack_into("<HB", head, 79, word, flags)
    return bytes(head) + body


class Tiling(unittest.TestCase):
    def test_every_element_has_a_place_of_its_own(self):
        for size in (4, 8, 16):
            for columns, rows in ((64, 32), (128, 128), (256, 128), (512, 512)):
                at = durango.element_offsets(columns, rows, size, durango.MACRO_TILES)
                # Whole macro tiles: the surface is filled without gaps or overlaps.
                np.testing.assert_array_equal(np.sort(at.ravel()), np.arange(columns * rows) * size)

    def test_measured_masks(self):
        # Solved from the library's 256x256 textures: units of 256 bytes, 16-byte blocks 4x4 to a unit, 8-byte blocks 8x4.
        at = durango.element_offsets(64, 64, 16, durango.MACRO_TILES) // 256
        self.assertEqual([int(at[0, 4 << b]) for b in range(4)], [32, 1, 3, 4])
        self.assertEqual([int(at[4 << b, 0]) for b in range(4)], [64, 17, 10, 140])
        at = durango.element_offsets(64, 64, 8, durango.MACRO_TILES) // 256
        self.assertEqual([int(at[0, 8 << b]) for b in range(3)], [1, 3, 4])
        self.assertEqual([int(at[4 << b, 0]) for b in range(4)], [32, 17, 10, 76])

    def test_small_tiles_run_row_by_row(self):
        at = durango.element_offsets(16, 16, 8, durango.LINEAR_TILES) // 8
        self.assertEqual([int(at[p]) for p in ((0, 1), (1, 0), (0, 2), (0, 8), (8, 0))], [1, 2, 4, 64, 128])


class Swatchbin(unittest.TestCase):
    def test_dds(self):
        blocks = np.arange(64 * 32, dtype="<u8")
        order = durango.element_offsets(64, 32, 8, durango.MACRO_TILES) // 8
        tiled = np.zeros_like(blocks)
        tiled[order.ravel()] = blocks
        data = swatchbin(256, 128, 14, 0x10, tiled.tobytes())
        out = durango.to_dds(data)
        self.assertEqual(struct.unpack_from("<II", out, 12), (128, 256))
        self.assertEqual(struct.unpack_from("<I", out, 128)[0], 72)
        self.assertEqual(out[148:], blocks.tobytes())
        self.assertEqual(durango.guid(data), "{03020100-0504-0706-0809-0A0B0C0D0E0F}")

    def test_other_files(self):
        self.assertFalse(durango.is_durango(b"burG\x01\x01" + bytes(90)))
        self.assertIsNone(durango.to_dds(swatchbin(64, 64, 19 << 5 | 14, 0, bytes(4096))))
        with self.assertRaises(ValueError):
            durango.to_dds(swatchbin(256, 256, 14, 0, bytes(100)))


class Palette(unittest.TestCase):
    def test_version_1_0_and_1_1(self):
        ref = b"metallic.materialbin"
        for old, head, fields in ((True, 40, "<H3fB"), (False, 44, "<I3fB")):
            layer = struct.pack(fields, 29, 1, 0.5, 0, len(ref)) + ref
            body = bytes([1, 1]) + layer
            header = bytearray(head)
            header[:6] = b"burG\0" if old else b"burG"
            at = head - 24
            header[at : at + 6] = b"LCNM\0" if old else b"LCNM"
            struct.pack_into("<III", header, head - 12, head, len(body), len(body))
            data = bytes(header) + body + bytes(-len(body) % 4)
            (colour,) = fh4.palette(data)
            self.assertEqual(colour.rgb, (255, 128, 0))
            with self.assertRaises(ValueError):
                fh4.palette(data[:-8])


class Names(unittest.TestCase):
    def test_later_names(self):
        old, new = next(iter(fh4.LATER_NAMES.items()))
        both = {old: "a", new: "b"}
        fh4._later_names(both)
        self.assertEqual(both, {old: "a", new: "b"})
        horizon2 = {old: "a", 530277512: "constant"}
        fh4._later_names(horizon2)
        self.assertEqual(horizon2, {new: "a", 530277512: "constant"})


if __name__ == "__main__":
    unittest.main()
