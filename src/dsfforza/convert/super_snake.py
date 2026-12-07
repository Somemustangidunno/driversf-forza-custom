"""The Shelby GT500 Super Snake's badging on the GT500 (2010): the stock cobra badges (grille, fenders, boot lid) out, the Super Snake's
(the cobra with its bars on the grille and each fender, the round badge on the boot lid: assets/stripe_text/badge_bars.png and badge_rear.png)
in as textured pieces: the badge's artwork is written into a free pocket of the car's own `nodamage` atlas (patch_atlas, called by
forza_materials.AtlasCache) and each badge is a few triangles along the art's outline, their UVs in that pocket, lifted off the body's own surface.
So the lettering stays readable: the DSF atlas packer takes the pocket's regions like any other texture the car uses.

Only the badges: no stripes (a police build has none: conversion's `not opts.police` guard) and no paint change. The SFPD GT500 is the Super Snake
by name and stats (port_car.POLICE_RENAMES / POLICE_TUNE) and by this; the plain GT500 keeps its cobras.
"""

from __future__ import annotations

import dataclasses

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from dsfforza import REPO
from dsfforza.convert import cutout
from dsfforza.convert import police
from dsfforza.formats import carbin

ART = REPO / "assets" / "stripe_text"
MEDIA = {"for_shelbygt500_10"}  # the GT500 (2010): the police build of it is the Super Snake
LODS = (1, 2)  # the LODs the badges are on (smaller than a texel on the coarser ones)
LIFT = 0.004  # m off the surface
TOLERANCE = 0.8  # texels: how far a badge's outline may be simplified
MIN_FACING = 0.3  # a triangle faces a badge when its normal is this much along the badge's outward direction
ATLAS = 2048  # the GT500's `nodamage_lod0` atlas, the one the converter reads for it (stripe_text.FINE_MASK)
# The free pocket of that atlas (352 x 264 texels at (1560, 1488): where the stock cobras' own texels were, 96% of the rest is used), as (x, y, width,
# height) in its texels: each badge at about 0.8 to 0.9 mm a texel (the art's own detail is about that)
# the black face of the boot badge in badge_rear.png (720 px square, turned level): centre and radius, measured
FACE_CENTRE, FACE_RADIUS = (379, 398), 186
POCKET = {"boot": (1568, 1496, 192, 192), "grille": (1768, 1496, 136, 84), "fender": (1768, 1588, 136, 84)}

# art file, atlas rectangle, centre, right, outward axis, width, height (m), section name (the damage plan's rule on its name,
# damage.host.section_rule: a grille badge goes with the front bumper, the boot lid's with the boot lid, a fender's with its body panel)
_H = 0.075
BADGES = (
    ("badge_bars.png", "grille", (0.29, 0.49, -2.27), (-1, 0, 0), (0, 0, -1), _H * 917 / 570, _H, "bumperFaSnake"),  # the grille (seen from the front -x is right)
    ("badge_bars.png", "fender", (-0.93, 0.50, -0.88), (0, 0, 1), (-1, 0, 0), 0.10, 0.062, "snakeFender"),  # the fender on the -x side (read towards +z)
    ("badge_bars.png", "fender", (0.93, 0.50, -0.88), (0, 0, -1), (1, 0, 0), 0.10, 0.062, "snakeFender"),  # the fender on the +x side
    ("badge_rear.png", "boot", (0.0, 0.7419, 2.30), (1, 0, 0), (0, 0, 1), 0.112, 0.112, "trunkSnake"),  # the boot badge's face, over the stock badge's own (ring kept)
)


def applies(media: str, police_kind) -> bool:
    return bool(police_kind) and media.lower() in MEDIA


def _stock(section: str, material: str, centroid) -> bool:
    """A triangle of the stock cobra badges that the new ones replace: the fenders' and the grille's emblems. The boot lid's round badge stays: its
    ring and dish are the badge's own model (311 triangles, about 18 cm across); only its face gets the Super Snake's artwork on top."""
    if section == "body":
        return material == "emblem"
    if section == "bumperFa":
        return material in ("emblem", "badge")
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


def _art(file: str, key: str, scale: float = 1.0):
    """The badge's artwork (RGBA) at the size of its pocket rectangle (x scale)."""
    _, _, w, h = POCKET[key]
    art = Image.open(ART / file).convert("RGBA")
    if key == "boot":  # the round badge's black face (the cobra, SUPER SNAKE, GT 500) cut from the art: the ring is the car's own
        cx, cy, r = FACE_CENTRE[0], FACE_CENTRE[1], FACE_RADIUS
        art = art.crop((round(cx - r), round(cy - r), round(cx + r), round(cy + r))).resize((round(w * scale), round(h * scale)), Image.LANCZOS)
        mask = Image.new("L", art.size, 0)
        ImageDraw.Draw(mask).ellipse((1, 1, art.width - 2, art.height - 2), fill=255)
        art.putalpha(mask)
        return art
    return art.resize((round(w * scale), round(h * scale)), Image.LANCZOS)


def _filled(art: Image.Image, radius: int = 6) -> np.ndarray:
    """The art's RGB with its transparent texels given the colour of the opaque ones round them (so a filtered texel at the outline does not
    pull in a dark or light fringe), alpha 255 all over: (h, w, 4) uint8."""
    px = np.asarray(art).astype(np.float32)
    a = (px[..., 3:4] > 128).astype(np.float32)
    rgb = Image.fromarray((px[..., :3] * a).astype(np.uint8))
    weight = Image.fromarray((a[..., 0] * 255).astype(np.uint8))
    blur_rgb = np.asarray(rgb.filter(ImageFilter.GaussianBlur(radius))).astype(np.float32)
    blur_w = np.asarray(weight.filter(ImageFilter.GaussianBlur(radius))).astype(np.float32)[..., None] / 255.0
    fill = blur_rgb / np.maximum(blur_w, 1e-3)
    out = np.where(a > 0, px[..., :3], np.minimum(fill, 255))
    return np.concatenate([out, np.full(out.shape[:2] + (1,), 255, np.float32)], axis=2).astype(np.uint8)


def patch_atlas(media: str, family: str, width: int, height: int, rgba):
    """`rgba` (the car's atlas) with the Super Snake's badge artwork in its free pocket (forza_materials.AtlasCache.get). A car whose geometry
    does not use the pocket is unaffected by it. Other cars and families: unchanged."""
    if family != "nodamage" or media.lower() not in MEDIA:
        return rgba
    scale = width / ATLAS
    px = np.frombuffer(bytes(rgba), np.uint8).reshape(height, width, 4).copy()
    done = set()
    for file, key, *_ in BADGES:
        if key in done:
            continue
        done.add(key)
        x, y, w, h = POCKET[key]
        art = _filled(_art(file, key, scale))
        px[round(y * scale) : round(y * scale) + art.shape[0], round(x * scale) : round(x * scale) + art.shape[1]] = art
    return bytearray(px.tobytes())


def badge_sections(sections, lods):
    """The Super Snake's badges as sections (one per name in BADGES): textured triangles along each badge's outline, UVs in the atlas pocket,
    positions on the surface of `sections` (the stock badges still in: they are part of the surface the new ones are fitted to)."""
    corners, normals = _surface_triangles(sections)
    built: dict[str, list] = {}
    for file, key, centre, right, outward, w, h, name in BADGES:
        right, outward = np.asarray(right, float), np.asarray(outward, float)
        axis = int(np.argmax(np.abs(outward)))
        plane = [i for i in range(3) if i != axis]
        x0, y0, rw, rh = POCKET[key]
        art = np.asarray(_art(file, key))
        tris, _ = cutout.mask_triangles((art[..., 3] > 128).tolist(), 0.0, 0.0, TOLERANCE)
        flat = None
        if key == "boot":  # the badge face is a flat disc over the stock badge's relief (the cobra stands off it): above the highest of it
            g = np.linspace(-0.5, 0.5, 15)
            grid = np.array([(centre[plane[0]] + gx * w * right[plane[0]], centre[plane[1]] + gy * h) for gx in g for gy in g if gx * gx + gy * gy <= 0.25])
            flat = float(_surface_at(corners, normals, outward, plane, grid, centre[axis]).max()) + LIFT / 2
        for t in tris:
            px = np.array(t, float)  # (3, 2) texels of the pocket rectangle, y down
            world = np.tile(np.asarray(centre, float), (3, 1)) + np.outer((px[:, 0] / rw - 0.5) * w, right)
            world[:, 1] += (0.5 - px[:, 1] / rh) * h
            world[:, axis] = flat if flat is not None else _surface_at(corners, normals, outward, plane, world[:, plane], centre[axis]) + outward[axis] * LIFT
            a, b, c = world
            n = np.cross(b - a, c - a)
            if np.linalg.norm(n) < 1e-12:
                continue
            uv = [((x0 + p[0]) / ATLAS, (y0 + p[1]) / ATLAS) for p in px]
            if n @ outward < 0:  # (wound to face out)
                b, c = c, b
                uv[1], uv[2] = uv[2], uv[1]
            built.setdefault(name, []).append(((a, b, c), uv, outward))
    out = []
    for name, tris in built.items():
        verts = [carbin.Vertex(tuple(float(v) for v in p), uv[i], (0.0, 0.0), tuple(float(v) for v in o)) for (pts, uv, o) in tris for i, p in enumerate(pts)]
        idx = list(range(len(verts)))
        subs = [carbin.SubSection("emblem", lod, 4, (0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0), list(idx)) for lod in sorted(lods) if lod in LODS]
        if not subs:
            continue
        lo = tuple(min(v.position[k] for v in verts) for k in range(3))
        hi = tuple(max(v.position[k] for v in verts) for k in range(3))
        out.append(carbin.Section(name, (0.0, 0.0, 0.0), lo, hi, list(verts), list(verts), subs, sections[0].version if sections else 0))
    return out


def black_front(sections):
    """`sections` with the lower front panel (Jack Rourke's car: the bumper's paint below 40 cm between -0.5 and 0.5 across) a flat black: whole paint
    triangles of the front bumper cut to that box, on a flat cell."""
    planes = ((1, 0.40, False), (0, 0.5, False), (0, -0.5, True))  # y below 0.40, x between -0.5 and 0.5 (police.whiten's cut planes)

    def pick(section, sub, pool, tris):
        if not tris or section.name != "bumperFa":
            return None
        near = {k for k, t in enumerate(tris) if np.mean([pool[i].position[1] for i in t]) < 0.55 and abs(np.mean([pool[i].position[0] for i in t])) < 0.7}
        return (near, planes) if near else None

    out, _ = police.whiten(sections, pick, rgb=(24, 24, 26), technique="dsf_panel", kinds=("textured", "tiling"), skip=())
    return out


def whiten_body(sections):
    """`sections` with all the body paint a flat white (Jack Rourke's car is never another colour): every paint triangle, mirrors and bumpers too,
    on a flat cell (police.whiten with nothing left out); the stripes are drawn over it."""
    out, _ = police.whiten(
        sections,
        lambda section, sub, pool, tris: (set(range(len(tris))), ()),
        rgb=police.WHITE,
        technique="dsf_panel",
        kinds=("textured", "tiling"),
        skip=(),
    )
    return out


def apply(sections):
    """`sections` with the Super Snake's badges in place of the stock cobras."""
    lods = {sub.lod for s in sections for sub in s.subsections}
    new = badge_sections(sections, lods)
    return [*_without_stock(sections), *new]
