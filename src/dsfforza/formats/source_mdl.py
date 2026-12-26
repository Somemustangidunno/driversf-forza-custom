"""Source engine models (.mdl 44-49 with .vvd and .dx90.vtx): the geometry of LOD 0, per material.

Used for props taken from a Garry's Mod addon the user owns (the spike strip and the helicopter of Unit Vehicles): the
models are read from the user's own copy at build time and are not part of this repository. Positions are in Source
units (inches); INCH converts them to metres.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass, field
from pathlib import Path

INCH = 0.0254


@dataclass
class Part:
    material: str  # the texture name from the model's texture list, e.g. "Blades"
    positions: list = field(default_factory=list)  # (x, y, z) per vertex, Source axes (x forward, y left, z up)
    normals: list = field(default_factory=list)
    uvs: list = field(default_factory=list)  # (u, v), v from the top as in Source
    triangles: list = field(default_factory=list)  # (a, b, c) indices into the lists above


@dataclass
class SourceModel:
    name: str
    parts: list
    texture_dirs: list

    def bounds(self):
        pts = [p for part in self.parts for p in part.positions]
        lo = tuple(min(p[i] for p in pts) for i in range(3))
        hi = tuple(max(p[i] for p in pts) for i in range(3))
        return lo, hi


def _cstr(data: bytes, at: int) -> str:
    end = data.index(b"\x00", at)
    return data[at:end].decode("latin-1")


def _vvd_vertices(data: bytes) -> list:
    """All vertices of LOD 0 in order (fixups applied): (pos, normal, uv)."""
    ident = data[:4]
    if ident != b"IDSV":
        raise ValueError("not a .vvd file")
    count0 = struct.unpack_from("<i", data, 16)[0]
    nfix, fix_at, vert_at = struct.unpack_from("<3i", data, 48)

    def vertex(i):
        o = vert_at + 48 * i
        return (
            struct.unpack_from("<3f", data, o + 16),
            struct.unpack_from("<3f", data, o + 28),
            struct.unpack_from("<2f", data, o + 40),
        )

    if nfix == 0:
        return [vertex(i) for i in range(count0)]
    out = []
    for k in range(nfix):
        lod, src, n = struct.unpack_from("<3i", data, fix_at + 12 * k)
        if lod >= 0:  # a fixup for LOD `lod` and above in detail: LOD 0 takes all of them
            out.extend(vertex(src + j) for j in range(n))
    return out


def load(mdl) -> SourceModel:
    mdl = Path(mdl)
    data = mdl.read_bytes()
    vvd = mdl.with_suffix(".vvd").read_bytes()
    vtx = mdl.with_suffix(".dx90.vtx").read_bytes()
    if data[:4] != b"IDST":
        raise ValueError("not a .mdl file")
    name = data[12:76].split(b"\x00")[0].decode("latin-1")
    n_tex, tex_at, n_cd, cd_at = struct.unpack_from("<4i", data, 204)
    n_skinref, _n_skinfam, skin_at, _n_bodyparts, bodypart_at = struct.unpack_from("<5i", data, 220)
    textures = []
    for i in range(n_tex):
        o = tex_at + 64 * i
        textures.append(_cstr(data, o + struct.unpack_from("<i", data, o)[0]))
    cd = []
    for i in range(n_cd):
        off = struct.unpack_from("<i", data, cd_at + 4 * i)[0]
        cd.append(_cstr(data, off))
    skin = list(struct.unpack_from(f"<{n_skinref}h", data, skin_at)) if n_skinref else list(range(n_tex))
    verts = _vvd_vertices(vvd)

    parts: dict = {}
    n_bp, bp_at = struct.unpack_from("<2i", vtx, 28)
    for b in range(n_bp):
        bo = bp_at + 8 * b
        n_models, model_at = struct.unpack_from("<2i", vtx, bo)
        mdl_bp = bodypart_at + 16 * b
        _name_idx, _n, _base, mdl_model_at = struct.unpack_from("<4i", data, mdl_bp)
        for m in range(n_models):
            mo = bo + model_at + 8 * m
            _n_lods, lod_at = struct.unpack_from("<2i", vtx, mo)
            lo = mo + lod_at  # LOD 0
            n_meshes, mesh_at = struct.unpack_from("<2i", vtx, lo)
            smodel = mdl_bp + mdl_model_at + 148 * m
            _n_mmesh, mmesh_at = struct.unpack_from("<2i", data, smodel + 72)
            model_vert_start = struct.unpack_from("<i", data, smodel + 84)[0] // 48  # a byte offset into the .vvd
            for k in range(n_meshes):
                mo2 = lo + mesh_at + 9 * k
                n_sg, sg_at = struct.unpack_from("<2i", vtx, mo2)
                mm = smodel + mmesh_at + 116 * k
                material, _mi, _nv, mesh_vert_off = struct.unpack_from("<4i", data, mm)
                ti = skin[material] if material < len(skin) else material
                tex = textures[ti] if ti < len(textures) else f"material{material}"
                part = parts.setdefault(material, Part(tex))
                for g in range(n_sg):
                    go = mo2 + sg_at + 25 * g
                    n_v, v_at, _n_i, i_at, n_s, s_at = struct.unpack_from("<6i", vtx, go)
                    local = []
                    for v in range(n_v):
                        orig = struct.unpack_from("<H", vtx, go + v_at + 9 * v + 4)[0]
                        pos, nor, uv = verts[model_vert_start + mesh_vert_off + orig]
                        local.append(len(part.positions))
                        part.positions.append(pos)
                        part.normals.append(nor)
                        part.uvs.append(uv)
                    for s in range(n_s):
                        so = go + s_at + 27 * s
                        s_ni, s_ii = struct.unpack_from("<2i", vtx, so)
                        s_flags = vtx[so + 18]
                        if not s_flags & 1:  # 1: a list of triangles
                            continue
                        idx = [struct.unpack_from("<H", vtx, go + i_at + 2 * (s_ii + j))[0] for j in range(s_ni)]
                        for j in range(0, s_ni - 2, 3):
                            part.triangles.append(tuple(local[idx[j + q]] for q in range(3)))
    return SourceModel(name, [parts[k] for k in sorted(parts)], cd)


def write_obj(model: SourceModel, path, scale: float = INCH) -> None:
    lines, base = [], 1
    for part in model.parts:
        lines.append(f"o {part.material}")
        lines += [f"v {x * scale:.5f} {y * scale:.5f} {z * scale:.5f}" for x, y, z in part.positions]
        lines += [f"f {a + base} {b + base} {c + base}" for a, b, c in part.triangles]
        base += len(part.positions)
    Path(path).write_text("\n".join(lines), encoding="utf-8")
