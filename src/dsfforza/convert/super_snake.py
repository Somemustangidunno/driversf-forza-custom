"""The Shelby GT500 Super Snake's badging on the GT500 (2010): the stock cobra badges (grille, fenders, boot lid) out, the Super Snake's
(the cobra with its bars on the grille and each fender, the round badge on the boot lid: assets/stripe_text/badge_bars.png and badge_rear.png)
in as flat-colour pieces, the way the police star is built (police._grouped_section), lifted off the body's own surface.

Only the badges: no stripes (a police build has none: conversion's `not opts.police` guard) and no paint change. The SFPD GT500 is the Super Snake
by name and stats (port_car.POLICE_RENAMES / POLICE_TUNE) and by this; the plain GT500 keeps its cobras.
"""

from __future__ import annotations

import dataclasses

import numpy as np
from PIL import Image

from dsfforza import REPO
from dsfforza.convert import cutout
from dsfforza.convert import police

ART = REPO / "assets" / "stripe_text"
MEDIA = {"for_shelbygt500_10"}  # the GT500 (2010): the police build of it is the Super Snake
LODS = (1, 2)  # the LODs the badges are on (smaller than a texel on the coarser ones)
LIFT = 0.004  # m off the surface
TOLERANCE = 1.1  # texels: how far the badge's outline may be simplified
MIN_FACING = 0.3  # a triangle faces a badge when its normal is this much along the badge's outward direction

# file, colours, working width in texels, centre, right, outward axis, width, height (m), section name (the damage plan's rule on its name,
# damage.host.section_rule: a grille badge goes with the front bumper, the boot lid's with the boot lid, a fender's with its body panel)
_H = 0.075
BADGES = (
    ("badge_bars.png", 3, 64, (0.29, 0.49, -2.27), (-1, 0, 0), (0, 0, -1), _H * 917 / 570, _H, "bumperFaSnake"),  # the grille (seen from the front -x is right)
    ("badge_bars.png", 3, 48, (-0.93, 0.50, -0.88), (0, 0, 1), (-1, 0, 0), 0.10, 0.062, "snakeFender"),  # the fender on the -x side (read towards +z)
    ("badge_bars.png", 3, 48, (0.93, 0.50, -0.88), (0, 0, -1), (1, 0, 0), 0.10, 0.062, "snakeFender"),  # the fender on the +x side
    ("badge_rear.png", 4, 56, (0.0, 0.739, 2.28), (1, 0, 0), (0, 0, 1), 0.165, 0.165, "trunkSnake"),  # the boot lid: the stock GT500 badge's size and place
)


def applies(media: str, police_kind) -> bool:
    return bool(police_kind) and media.lower() in MEDIA


def _stock(section: str, material: str, centroid) -> bool:
    """A triangle of the stock cobra badges: the fenders' and the grille's emblems, the boot lid's round badge (not its lettering)."""
    if section == "body":
        return material == "emblem"
    if section == "bumperFa":
        return material in ("emblem", "badge")
    if section == "trunk":
        return material in ("emblem", "badge") and abs(centroid[0]) < 0.10 and centroid[1] < 0.83
    return False


def _without_stock(sections):
    out = []
    for section in sections:
        subs = []
        for sub in section.subsections:
            if sub.material in ("emblem", "badge") and section.name in ("body", "bumperFa", "trunk") and sub.triangles():
                pool = section.vertices_for(sub)
                keep = [t for t in sub.triangles() if not _stock(section.name, sub.material, np.mean([pool[i].position for i in t], axis=0))]
                if len(keep) != len(sub.triangles()):
                    if not keep:
                        continue
                    sub = dataclasses.replace(sub, index_type=4, indices=[i for t in keep for i in t])
            subs.append(sub)
        out.append(dataclasses.replace(section, subsections=subs))
    return out


def _surface_triangles(sections):
    """The finest LOD's triangles of the exterior (corners (n, 3, 3), normals (n, 3)) the badges sit on: everything but glass and the interior."""
    tris = []
    for section in sections:
        n = section.name.lower()
        if n.startswith(("glass", "lexan", "interior", "seat", "steering", "undercarriage", "wheel")):
            continue
        for sub in section.subsections:
            if sub.lod != 1 or not sub.triangles():
                continue
            pool = section.vertices_for(sub)
            tris.append(np.array([[pool[i].position for i in t] for t in sub.triangles()], float))
    corners = np.concatenate(tris) if tris else np.zeros((0, 3, 3))
    normals = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
    size = np.linalg.norm(normals, axis=1)
    keep = size > 1e-12
    return corners[keep], normals[keep] / size[keep][:, None]


def _surface_at(corners, normals, outward, plane, pts, fallback):
    """The coordinate along `outward`'s axis of the outermost surface under each of `pts` (n, 2; the two other axes `plane`), `fallback` where none."""
    axis = int(np.argmax(np.abs(outward)))
    sign = float(outward[axis])
    facing = normals @ np.asarray(outward, float) >= MIN_FACING
    tri = corners[facing]
    out = np.full(len(pts), fallback, float)
    if not len(tri):
        return out
    a, b = tri[:, :, plane[0]], tri[:, :, plane[1]]
    best = np.full(len(pts), -np.inf)
    for k, (u, v) in enumerate(pts):
        near = (np.minimum.reduce(a.T) - 0.005 <= u) & (np.maximum.reduce(a.T) + 0.005 >= u) & (np.minimum.reduce(b.T) - 0.005 <= v) & (np.maximum.reduce(b.T) + 0.005 >= v)
        for i in np.nonzero(near)[0]:
            (x0, y0), (x1, y1), (x2, y2) = zip(a[i], b[i])
            det = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
            if abs(det) < 1e-14:
                continue
            l0 = ((y1 - y2) * (u - x2) + (x2 - x1) * (v - y2)) / det
            l1 = ((y2 - y0) * (u - x2) + (x0 - x2) * (v - y2)) / det
            l2 = 1 - l0 - l1
            if min(l0, l1, l2) < -0.02:
                continue
            h = l0 * tri[i, 0, axis] + l1 * tri[i, 1, axis] + l2 * tri[i, 2, axis]
            if sign * h > best[k]:
                best[k], out[k] = sign * h, h
    return out


def _layers(path, colours, width):
    """[(rgb, triangles in texel coordinates (y down))] of the art: its opaque texels in `colours` flat colours, the darkest first (drawn under)."""
    art = Image.open(path).convert("RGBA")
    art = art.resize((width, max(1, round(art.height * width / art.width))), Image.LANCZOS)
    rgba = np.asarray(art)
    solid = rgba[..., 3] > 128
    quant = np.asarray(Image.fromarray(rgba[..., :3]).quantize(colors=colours, method=Image.MEDIANCUT))
    palette = np.array(Image.fromarray(rgba[..., :3]).quantize(colors=colours, method=Image.MEDIANCUT).getpalette()[: 3 * colours]).reshape(colours, 3)
    out = []
    for c in np.argsort(palette.sum(1)):
        mask = solid & (quant == c)
        if mask.sum() < 4:
            continue
        tris, _ = cutout.mask_triangles(mask.tolist(), 0.0, 0.0, TOLERANCE)
        out.append((tuple(int(v) for v in palette[c]), tris, art.size))
    return out


def badge_sections(sections, lods):
    """The Super Snake's badges as sections (one per name in BADGES), from the art, on the surface of `sections` (the stock badges still in:
    they are part of the surface the new ones are fitted to)."""
    corners, normals = _surface_triangles(sections)
    groups: dict[str, dict] = {}
    for file, colours, width, centre, right, outward, w, h, name in BADGES:
        right, outward = np.asarray(right, float), np.asarray(outward, float)
        axis = int(np.argmax(np.abs(outward)))
        plane = [i for i in range(3) if i != axis]
        for rgb, tris, (tw, th) in _layers(ART / file, colours, width):
            for t in tris:
                px = np.array(t, float)  # (3, 2) texel coordinates
                world = np.tile(np.asarray(centre, float), (3, 1)) + np.outer((px[:, 0] / tw - 0.5) * w, right)
                world[:, 1] += (0.5 - px[:, 1] / th) * h
                world[:, axis] = _surface_at(corners, normals, outward, plane, world[:, plane], centre[axis]) + outward[axis] * LIFT
                a, b, c = world
                n = np.cross(b - a, c - a)
                if np.linalg.norm(n) < 1e-12:
                    continue
                if n @ outward < 0:  # (wound to face out)
                    b, c = c, b
                groups.setdefault(name, {}).setdefault(rgb, []).append(((tuple(a), tuple(b), tuple(c)), tuple(outward)))
    out = []
    for name, by_colour in groups.items():
        section = police._grouped_section(name, by_colour, lods, sections, lambda lod: lod in LODS)
        if section is not None:
            out.append(section)
    return out


def apply(sections):
    """`sections` with the Super Snake's badges in place of the stock cobras."""
    lods = {sub.lod for s in sections for sub in s.subsections}
    new = badge_sections(sections, lods)
    return [*_without_stock(sections), *new]
