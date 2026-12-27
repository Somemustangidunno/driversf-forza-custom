"""Reads a Need for Speed: Hot Pursuit (2010 / Remastered) `bnd2` bundle (research/nfs-hp.md).

uv run python tools/re/nfs_bundle.py VEHICLES/VEH_383155_MS.BIN
"""

from __future__ import annotations

import collections
import struct
import sys
import zlib
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Resource:
    id: int
    type: int
    blocks: list[bytes]
    imports: list[tuple[int, int]] = field(default_factory=list)  # (resource id, where it is bound)


def read(path: Path) -> list[Resource]:
    data = Path(path).read_bytes()
    if data[:4] != b"bnd2":
        raise ValueError(f"{path}: not a bnd2 bundle")
    count, table = struct.unpack_from("<2I", data, 16)
    bases = struct.unpack_from("<4I", data, 24)
    out = []
    for at in range(table, table + 80 * count, 80):
        uid = struct.unpack_from("<Q", data, at)[0]
        sizes, packed, offsets = (struct.unpack_from("<4I", data, at + k) for k in (16, 32, 48))
        import_at, kind, imports = struct.unpack_from("<IIH", data, at + 64)
        blocks = []
        for base, size, stored, offset in zip(bases, sizes, packed, offsets, strict=True):
            size &= 0x0FFFFFFF
            raw = data[base + offset : base + offset + (stored or size)] if size else b""
            blocks.append(zlib.decompress(raw) if stored and raw[:1] == b"x" else raw)
        bound = [struct.unpack_from("<QI", blocks[0], import_at + 16 * i) for i in range(imports)]
        out.append(Resource(uid, kind, blocks, bound))
    return out


if __name__ == "__main__":
    kinds = collections.Counter(r.type for r in read(Path(sys.argv[1])))
    print({hex(k): n for k, n in kinds.most_common()})
