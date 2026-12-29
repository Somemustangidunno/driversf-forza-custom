"""Xbox One swatchbins (Forza Horizon 2): a "burG" 1.0 bundle with one TXCB blob in the console's own tiled layout, as a linear DDS.

The TXCH header ends in the GPU's descriptor: a 16-bit word with the tile mode in its low five bits (13 1D thin, 14 2D thin) and the format in
the next five, numbered as in the later games' headers. Elements (4x4 blocks, or pixels) sit in 8x8 micro tiles in Morton order. 1D: micro tiles
row by row. 2D: 64x32-element macro tiles row by row; inside one, the micro tile's column and row bits are XORed into the address, which also
spreads the macro tiles over the banks. The masks were solved from the edges of ~100 library textures at a time and give the same rule for
8- and 16-byte blocks; only the largest mip is read.
"""

import struct
from uuid import UUID

import numpy as np

HEADER = 0x53
# Format number: DXGI format, its sRGB twin, bytes per element, pixels per element side.
FORMATS = {
    0: (71, 72, 8, 4),
    1: (74, 75, 16, 4),
    2: (77, 78, 16, 4),
    3: (80, 80, 8, 4),
    4: (81, 81, 8, 4),
    5: (83, 83, 16, 4),
    6: (84, 84, 16, 4),
    9: (98, 99, 16, 4),
    13: (28, 29, 4, 1),
}
LINEAR_TILES, MACRO_TILES = 13, 14
MACRO_X, MACRO_Y = 8, 4  # micro tiles
UNIT = 256  # bytes: the pipe interleave
# Address bits (in units) of the micro tile's column and row bits.
COLUMN_BITS, ROW_BITS = (1, 3, 4, 8, 16), (17, 10, 12)


def is_durango(data):
    return data[:6] == b"burG\x01\x00" and data[16:20] == b"BCXT" and data[40:44] == b"HCXT"


def guid(data):
    return "{" + str(UUID(bytes_le=data[48:64])).upper() + "}"


def _masked(values, masks):
    out = np.zeros_like(values)
    for bit, mask in enumerate(masks):
        out ^= np.where((values >> bit) & 1, mask, 0)
    return out


def _micro_order():
    y, x = np.mgrid[:8, :8]
    return sum(((x >> b) & 1) << (2 * b) | ((y >> b) & 1) << (2 * b + 1) for b in range(3))


def element_offsets(columns, rows, size, mode):
    """Byte offset of every element of a surface, as (rows, columns)."""
    y, x = np.mgrid[:rows, :columns]
    tx, ty = x >> 3, y >> 3
    inside = _micro_order()[y & 7, x & 7] * size
    tile = 64 * size
    if mode == LINEAR_TILES:
        return (ty * ((columns + 7) // 8) + tx) * tile + inside
    if mode != MACRO_TILES or tile < UNIT:
        raise ValueError(f"tile mode {mode} with {size}-byte elements")
    macro = ty // MACRO_Y * -(-columns // (8 * MACRO_X)) + tx // MACRO_X
    # A micro tile is one, two or four units; the bits that choose among them lie above the eight units of a pipe row's banks.
    split = tile // UNIT
    unit = _masked(tx, COLUMN_BITS) ^ _masked(ty, ROW_BITS) ^ (inside // UNIT * 32) ^ (macro * 32 * split)
    return unit * UNIT + inside % UNIT


def to_dds(data):
    """The largest mip as a DX10 DDS, or None for a format no car material uses."""
    if not is_durango(data):
        raise ValueError("not an Xbox One swatchbin")
    width, height = struct.unpack_from("<HH", data, 64)
    word, flags = struct.unpack_from("<HB", data, 79)
    mode, number = word & 31, word >> 5 & 31
    if number not in FORMATS:
        return None
    unorm, srgb, size, side = FORMATS[number]
    columns, rows = -(-width // side), -(-height // side)
    offsets = element_offsets(columns, rows, size, mode)
    body = np.frombuffer(data, np.uint8, offset=HEADER)
    if int(offsets.max()) + size > len(body):
        raise ValueError(f"{width}x{height} texture is cut short")
    pixels = body[: len(body) // size * size].reshape(-1, size)[offsets.ravel() // size].tobytes()
    flag = 0x8 if side == 1 else 0x80000  # pitch, linear size
    header = struct.pack(
        "<4s7I44x", b"DDS ", 124, 0x1007 | flag, height, width, len(pixels) // (rows if side == 1 else 1), 0, 1
    )
    header += struct.pack("<2I4s5I", 32, 4, b"DX10", 0, 0, 0, 0, 0) + struct.pack("<5I", 0x1000, 0, 0, 0, 0)
    return header + struct.pack("<5I", srgb if flags & 0x10 else unorm, 3, 0, 1, 0) + pixels
