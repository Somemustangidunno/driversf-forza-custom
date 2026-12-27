"""Cars of Need for Speed: Hot Pursuit (2010): `VEHICLES/VEH_<id>_MS.BIN` (research/nfs-hp.md).

A car is a `bnd2` bundle. Its graphics spec (0x106) names two models of the car's own (the body and a second one) and one row of
wheel models a corner, each with its place; a model (0x51) lists renderables (0x5), finest first; a renderable is meshes, each a
triangle strip with one material (0x2), whose first import is its shader (SHADERS.BNDL, which has the names).
Units are metres, y up, z forward, as in DSF's own data. Every vertex follows two bones of the car's deformation.
"""

from __future__ import annotations

import re
import struct
import zlib
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import numpy as np

RENDERABLE, MATERIAL, TEXTURE, MODEL, SPEC = 0x5, 0x2, 0x1, 0x51, 0x106
VECTORS = (3, 2, 1)  # how many unit vectors (normal, tangents) may follow the 8 bytes of the position
FLOAT_STRIDE = 28
WHEELS = ("RearRight", "RearLeft", "FrontRight", "FrontLeft")


@dataclass(slots=True)
class Resource:
    id: int
    type: int
    blocks: list[bytes]
    imports: list[tuple[int, int]] = field(default_factory=list)  # (resource id, where it is bound)


@dataclass(slots=True)
class Mesh:
    material: int  # resource id
    shader: str
    positions: np.ndarray  # (n, 3)
    normals: np.ndarray  # (n, 3)
    uvs: np.ndarray  # (n, sets, 2)
    bones: np.ndarray  # (n, 2)
    weights: np.ndarray  # (n, 2), 0 to 1
    parts: np.ndarray  # (n,): the hanging part the vertex belongs to (0: none), and
    looseness: np.ndarray  # (n,): how far it follows that, 0 to 1
    triangles: np.ndarray  # (m, 3)


@dataclass(slots=True)
class Wheel:
    name: str
    position: tuple[float, float, float]
    models: list[int]


@dataclass(slots=True)
class Car:
    resources: dict[int, Resource]
    models: list[int]  # the car's own: the body, the second one
    wheels: list[Wheel]
    shaders: dict[int, str]

    def lods(self, model: int) -> list[int]:
        """The model's renderables, finest first."""
        return [i for i, _ in self.resources[model].imports if self.resources[i].type == RENDERABLE]

    def meshes(self, renderable: int) -> list[Mesh]:
        return list(_meshes(self, self.resources[renderable]))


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


@lru_cache(maxsize=2)
def shader_names(path: Path) -> dict[int, str]:
    """{resource id: the shader's name} of SHADERS.BNDL"""
    out = {}
    for r in read(path):
        name = re.search(rb"(?:Vehicle|Decal|Glass|World|Wheel|Tyre|Character)_[A-Za-z0-9_]+", r.blocks[0])
        if name:
            out[r.id] = name[0].decode()
    return out


def load(game: Path, car: int, part: str = "MS") -> Car:
    """`game`: the folder of Hot Pursuit (2010); `part` GR: the car's upgrade file."""
    resources = {r.id: r for r in read(Path(game) / "VEHICLES" / f"VEH_{car}_{part}.BIN")}
    spec = next(r for r in resources.values() if r.type == SPEC)
    data = spec.blocks[0]
    own, _count, _, rows = struct.unpack_from("<4I", data, 0)
    bound = {at & 0x7FFFFFFF: i for i, at in spec.imports}
    models, at = [], own
    while at in bound and resources.get(bound[at]) and resources[bound[at]].type == MODEL:
        models.append(bound[at])
        at += 4
    wheels = []
    for row in range(rows, rows + 0x50 * len(WHEELS), 0x50):
        first, _, n = struct.unpack_from("<3I", data, row)
        name = data[row + 12 : row + 32].split(b"\0")[0].decode("latin1")
        if name not in WHEELS:
            break
        place = struct.unpack_from("<3f", data, row + 32)
        wheels.append(Wheel(name, place, [bound[first + 4 * i] for i in range(n) if first + 4 * i in bound]))
    shaders = shader_names(Path(game) / "SHADERS.BNDL")
    named = {r.id: shaders.get(r.imports[0][0], "") for r in resources.values() if r.type == MATERIAL and r.imports}
    return Car(resources, models, wheels, named)


def texture(resource: Resource) -> tuple[str, int, int, bytes]:
    """(its DXT format, width, height, the blocks of every mip) of a texture."""
    fourcc, width, height = struct.unpack_from("<4s2H", resource.blocks[0], 12)
    return fourcc.decode("latin1"), width, height, resource.blocks[1]


def _triangles(strip: np.ndarray) -> np.ndarray:
    tris = np.stack([strip[:-2], strip[1:-1], strip[2:]], 1).astype(np.int64)
    # the winding turns with every index since the strip's start (0xFFFF starts a new one)
    index = np.arange(len(strip))
    start = np.maximum.accumulate(np.where(strip == 0xFFFF, index + 1, 0))
    odd = (index - start)[: len(tris)] % 2 == 1
    tris[odd] = tris[odd][:, [1, 0, 2]]
    a, b, c = tris.T
    return tris[(tris != 0xFFFF).all(1) & (a != b) & (b != c) & (a != c)]


def _layout(data: bytes, start: int, size: int, n: int) -> tuple[int, int, bool]:
    """(stride, where the bones or else the UVs start, whether there are bones). Nothing names the layout: a vertex is a position
    (8 bytes), one to three unit vectors, on the car's own meshes the bones and their weights (4 and 4 bytes, of the last two a pair),
    and 4 bytes a UV set. A small mesh's data is padded, so the stride may be under size / n."""
    plain = None
    for stride in range(size // n // 4 * 4, 23, -4):
        raw = np.frombuffer(data, np.uint8, n * stride, start).reshape(n, stride)
        for vectors in VECTORS:
            at = 8 + 12 * vectors
            if at + 4 > stride:
                continue
            with np.errstate(all="ignore"):
                units = np.linalg.norm(
                    raw[:, 8:at].copy().view("<f4").reshape(n, vectors, 3).astype(np.float64), axis=2
                )
                share = float((np.abs(units - 1) < 0.02).mean())
            # the pair of weights is proof enough of a layout with bones (a few meshes have vertices with no normal)
            # (rounding and a few stray vertices: not every pair adds up to 255)
            if at + 8 <= stride and (abs(raw[:, at + 6 : at + 8].astype(int).sum(1) - 255) <= 2).mean() > 0.9:
                return stride, at, True
            if share > 0.9 and plain is None:
                plain = stride, at, False
    if plain is not None:
        return plain
    raise ValueError(f"no known vertex layout: {size} bytes for {n} vertices")


def _rigid(material: int, shader: str, positions, normals, uvs, triangles) -> Mesh:
    n = len(positions)
    return Mesh(
        material=material,
        shader=shader,
        positions=positions,
        normals=normals,
        uvs=uvs,
        bones=np.zeros((n, 2), np.uint8),
        weights=np.tile(np.float32([0, 1]), (n, 1)),
        parts=np.zeros(n, np.uint8),
        looseness=np.zeros(n, np.float32),
        triangles=triangles,
    )


def _meshes(car: Car, renderable: Resource):
    head, data = renderable.blocks[:2]
    count = struct.unpack_from("<H", head, 0x12)[0]
    records = struct.unpack_from(f"<{count}I", head, struct.unpack_from("<I", head, 0x14)[0])
    bound = {at: i for i, at in renderable.imports}
    for at in records:
        words = struct.unpack_from("<28I", head, at)
        indices, first, start, size = words[20], words[21], words[24], words[26]
        strip = np.frombuffer(data, "<u2", indices, first).astype(np.int64)
        used = strip[strip != 0xFFFF]
        if not len(used):
            continue
        n = int(used.max()) + 1
        if size // n // 4 * 4 == FLOAT_STRIDE:  # a few small meshes with no bones: position, normal, one UV set
            raw = np.frombuffer(data, np.uint8, n * FLOAT_STRIDE, start).reshape(n, FLOAT_STRIDE)
            floats = raw[:, :24].copy().view("<f4")
            if (np.abs(np.linalg.norm(floats[:, 3:], axis=1) - 1) < 0.02).all():
                material = bound.get(at + 0x28, 0)
                uvs = raw[:, 24:].copy().view("<f2").reshape(n, 1, 2).astype(np.float32)
                yield _rigid(
                    material, car.shaders.get(material, ""), floats[:, :3], floats[:, 3:], uvs, _triangles(strip)
                )
                continue
        stride, uv, boned = _layout(data, start, size, n)
        raw = np.frombuffer(data, np.uint8, n * stride, start).reshape(n, stride)
        skin = (
            raw[:, uv : uv + 8].astype(np.float32) if boned else np.tile(np.float32([0, 0, 0, 0, 0, 0, 0, 255]), (n, 1))
        )
        uv += 8 if boned else 0
        sets = (stride - uv) // 4
        material = bound.get(at + 0x28, 0)
        yield Mesh(
            material=material,
            shader=car.shaders.get(material, ""),
            positions=raw[:, :6].copy().view("<i2").astype(np.float32) / 4096,
            normals=raw[:, 8:20].copy().view("<f4"),
            uvs=raw[:, uv : uv + 4 * sets].copy().view("<f2").reshape(n, sets, 2).astype(np.float32),
            bones=skin[:, 2:4].astype(np.uint8),
            weights=skin[:, 6:8] / 255,
            parts=skin[:, 0].astype(np.uint8),
            looseness=skin[:, 4] / 255,
            triangles=_triangles(strip),
        )
