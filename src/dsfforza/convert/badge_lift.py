"""Forza's badges far enough off the paint (the SFPD fork).

A maker's or model's badge is a flat patch of the material "badge" over a curved panel or over its "emblem" (which is solid: left as it is). Forza draws it with a depth bias; DSF's body
shaders have none, so where the patch comes within a millimetre of the skin the two fight for the depth buffer (the right end of the Acura TSX's
trunk logo, whose letters lie 0.9 mm over its backing: the user, 2026-12-28). Each patch is moved straight out by what it lacks."""

from __future__ import annotations

from dataclasses import replace

import numpy as np

from dsfforza.convert import forza_materials as fm
from dsfforza.formats.carbin import _VertexPool, pool_arrays

MATERIAL = "badge"
CLEAR = 0.002  # m off the skin at LOD 1, half as much again for each coarser one (as cutout.STRIPE_LIFT)
DEEPEST = 0.0003  # m: a patch with anything farther before it than this lies behind it on purpose (inside a ring, under solid letters)
MOST = 0.3  # m2: a bigger patch is artwork over a whole panel, which follows its shape
_STEPS = 6  # samples along a triangle's edge


def _samples() -> np.ndarray:
    n = _STEPS
    return np.array([(i / n, j / n, (n - i - j) / n) for i in range(n + 1) for j in range(n + 1 - i)])


def lift(body: list, lods) -> tuple[list, int]:
    """(the body with its badges lifted, how many patches were)."""
    from dsfforza.convert.damage.parts import part_components_arrays

    out, count = list(body), 0
    for at, section in enumerate(body):
        moved: dict[int, tuple[float, float, float]] = {}
        for lod in sorted(n for n in lods if n > 0):
            badges = [u for u in section.subsections if u.lod == lod and u.material == MATERIAL and len(u.tri_array())]
            if not badges:
                continue
            pos, facing = pool_arrays(section.lod_vertices)[:2]
            rest = [
                u.tri_array()
                for u in section.subsections
                if u.lod == lod
                and u.material != MATERIAL
                and fm.classify(u.material)[0] != fm.SKIP
                and len(u.tri_array())
            ]
            if not rest:
                continue
            others = np.concatenate(rest)
            shared = set(np.unique(others).tolist())
            faces = np.concatenate([u.tri_array() for u in badges])
            # (joined by place: halves of one patch need not share their vertices)
            _, place = np.unique(np.rint(pos * 1e5).astype(np.int64), axis=0, return_inverse=True)
            comps = np.asarray(part_components_arrays(place.reshape(-1)[faces], len(pos)))
            clear, patches = CLEAR * (1 + 0.5 * (lod - 1)), []
            for comp in np.unique(comps):
                own = faces[comps == comp]
                verts = np.unique(own)
                if shared.intersection(verts.tolist()) or moved.keys() & set(verts.tolist()):
                    continue
                outward = facing[verts].mean(axis=0)
                patches.append((_over(pos[own], pos[others], outward)[1], own, verts, outward))
            # from the paint up: a patch may lie on another, and rises with it
            stock = skin = pos[others]
            for _, own, verts, outward in sorted(patches, key=lambda x: x[0]):
                least, _, normal = _over(pos[own], skin, outward)
                on_top = _over(pos[own], stock, outward)[0] >= -DEEPEST
                by = clear - least if on_top and least < clear else 0.0
                if by > 0:
                    moved.update((v, tuple((pos[v] + normal * by).tolist())) for v in verts.tolist())
                    count += 1
                stock, skin = np.concatenate([stock, pos[own]]), np.concatenate([skin, pos[own] + normal * by])
        if moved:
            old = section.lod_vertices
            pool = _VertexPool(list(old), position_step=getattr(old, "position_step", None))
            for v, p in moved.items():
                pool[v] = replace(pool[v], position=p)
            out[at] = replace(section, lod_vertices=pool)
    return out, count


def _over(patch: np.ndarray, skin: np.ndarray, outward) -> tuple[float, float, np.ndarray]:
    """(least, median) distance of the patch (n, 3, 3) above the skin, its direction outwards (as its vertex normals point, its winding may be
    either). Infinite where there is no skin close by, or the patch is not one to move."""
    far = (np.inf, np.inf, np.zeros(3))
    cross = np.cross(patch[:, 1] - patch[:, 0], patch[:, 2] - patch[:, 0])
    if np.linalg.norm(cross, axis=1).sum() / 2 > MOST:
        return far
    normal = cross.sum(axis=0)
    size = float(np.linalg.norm(normal))
    if size < 0.8 * float(np.linalg.norm(cross, axis=1).sum()) or size < 1e-9:  # not flat
        return far
    normal /= size if float(normal @ np.asarray(outward)) >= 0 else -size
    points = np.einsum("sk,nkc->nsc", _samples(), patch).reshape(-1, 3)
    lo, hi = points.min(axis=0) - 0.03, points.max(axis=0) + 0.03
    near = skin[((skin.max(axis=1) >= lo) & (skin.min(axis=1) <= hi)).all(axis=1)]
    if not len(near):
        return far
    a, e1, e2 = near[:, 0], near[:, 1] - near[:, 0], near[:, 2] - near[:, 0]
    h = np.cross(normal, e2)
    det = (e1 * h).sum(axis=1)
    facing = np.abs(det) > 1e-10
    a, e1, e2, h, det = a[facing], e1[facing], e2[facing], h[facing], det[facing]
    gaps = []
    for p in points:
        s = p - a
        u = (s * h).sum(axis=1) / det
        q = np.cross(s, e1)
        v = (q @ normal) / det
        t = (e2 * q).sum(axis=1) / det  # along the normal: positive is skin in front of the patch
        on = (u >= -1e-6) & (v >= -1e-6) & (u + v <= 1 + 1e-6) & (np.abs(t) < 0.02)
        if on.any():
            gaps.append(-float(t[on].max()))
    return (min(gaps), float(np.median(gaps)), normal) if gaps else far
