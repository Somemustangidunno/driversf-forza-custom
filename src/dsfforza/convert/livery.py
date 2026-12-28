"""Race-livery decals: the `liveryBadge` subsections that point at real artwork.

Forza's `liveryBadge` technique is the livery decal slot. Its raw UV0 spans the whole unit
square (a texture of its own: the player's livery) and m_UVOffsetScale squeezes that onto a
patch of the car's atlas. On a road car the patch is arbitrary (the KOE_Agera_11's wing pair
lands on a 3-texel column of seat artwork: research/forza-materials.md), so the technique is
skipped (forza_materials: SKIP). On a factory race car the patch is the sponsor art: the
NIS_23_GTR_08's `hooda` slot is the "23 / AUTOBACS" number panel, 93% opaque texels.

`mark_art` renames (in copies) the subsections whose footprint is real artwork to `liveryBadge_art`,
which the material tables treat as an alpha-tested textured badge (nodamage family), so the
alpha cut-out and atlas packing that emblems get apply to them. The rest stay `liveryBadge`
and are skipped as before. A footprint is artwork when it is at least ART_MIN_TEXELS wide
and high (in the 1024 reference atlas) and a triangle's texels are mostly opaque for at
least ART_MIN_TRIANGLES of its triangles.
"""

from __future__ import annotations

import dataclasses
import sqlite3

import numpy as np

from dsfforza.convert import forza_materials as fm

TECHNIQUE = "liveryBadge"
ART = "liveryBadge_art"
ART_MIN_TEXELS = 12  # footprint width and height, in texels of the reference atlas
ART_OPAQUE = 0.5  # a triangle counts when this share of its texels passes the alpha test
ART_MIN_TRIANGLES = 2  # triangles on opaque texels a subsection needs
ALPHA_PASS = 128  # Forza's alpha test (cutout.ALPHA_PASS)


def _triangle_opaque(alpha: np.ndarray, pts: list[tuple[float, float]]) -> tuple[float, int]:
    """(share of the texel centres inside the triangle that pass the alpha test, texels)."""
    height, width = alpha.shape
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1 = int(max(0, min(xs))), int(min(width - 1, max(xs))) + 1
    y0, y1 = int(max(0, min(ys))), int(min(height - 1, max(ys))) + 1
    if x1 <= x0 or y1 <= y0:
        return 0.0, 0
    gx, gy = np.meshgrid(np.arange(x0, x1) + 0.5, np.arange(y0, y1) + 0.5)
    (ax, ay), (bx, by), (cx, cy) = pts
    d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if abs(d) < 1e-9:
        return 0.0, 0
    l1 = ((by - cy) * (gx - cx) + (cx - bx) * (gy - cy)) / d
    l2 = ((cy - ay) * (gx - cx) + (ax - cx) * (gy - cy)) / d
    inside = (l1 >= 0) & (l2 >= 0) & (l1 + l2 <= 1)
    n = int(inside.sum())
    if n == 0:
        return 0.0, 0
    return float((alpha[y0:y1, x0:x1][inside] >= ALPHA_PASS).mean()), n


def is_art(section, sub, alpha: np.ndarray) -> bool:
    """Whether a `liveryBadge` subsection's UV footprint is artwork (see the module doc)."""
    m = fm.resolve(section, sub)
    if m.kind != "textured":
        return False
    height, width = alpha.shape
    u0, v0, u1, v1 = m.bounds
    if (u1 - u0) * width < ART_MIN_TEXELS or (v1 - v0) * height < ART_MIN_TEXELS:
        return False
    pool = section.vertices_for(sub)
    good = 0
    for tri in sub.triangles():
        share, texels = _triangle_opaque(alpha, [((u := m.uv(pool[i].uv0))[0] * width, u[1] * height) for i in tri])
        good += share >= ART_OPAQUE and texels >= ART_MIN_TEXELS
        if good >= ART_MIN_TRIANGLES:
            return True
    return False


def mark_art(sections, car_dir, lods=None):
    """`sections` with the artwork `liveryBadge` subsections of a car's main carbin renamed to
    ART (new section objects where something changed), and how many; only those at `lods` when
    given. The atlas is the car's nodamage texture; without one nothing changes."""
    if not any(sub.material == TECHNIQUE for s in sections for sub in s.subsections):
        return sections, 0
    try:
        width, height, rgba = fm.AtlasCache(car_dir).get(fm.NODAMAGE)
    except (FileNotFoundError, OSError):
        return sections, 0
    alpha = np.frombuffer(rgba, dtype=np.uint8)[3::4].reshape(height, width)
    out, marked = [], 0
    for section in sections:
        subs = []
        for sub in section.subsections:
            if sub.material == TECHNIQUE and (lods is None or sub.lod in lods) and is_art(section, sub, alpha):
                sub = dataclasses.replace(sub, material=ART)
                marked += 1
            subs.append(sub)
        out.append(dataclasses.replace(section, subsections=subs) if subs != section.subsections else section)
    return out, marked


# --- livery printed in the body atlas -----------------------------------------------------
#
# A factory race car's livery (the Audi A4 DTM's white, black and red, the Porsche GT3 Cups')
# is not a decal slot: it is in the body atlas, under the body paint's own triangles, and
# Forza draws those triangles from the atlas. DSF's paint material samples a shared texture
# instead, so the car came out one flat colour. The cars the game database marks
# `HasRaceLivery` whose paint triangles sit on inked texels get their paint subsections
# drawn from the car's atlas (`dsf_livery~body`), like any other textured part: the livery
# in its own colours, without the paint's clear coat or the palette choice.

BAKE_TECHNIQUE = "dsf_livery"
INK_RGB = 170  # a texel is ink when its darkest channel is below this (near-white = bare paint)
BAKE_MIN_INK = 0.005  # (was 0.2: the BMW V12 LMR, M5 Design, Porsche GT1, Z4 GT3 and ten more flagged cars have sparse livery and came out plain)  # share of the paint triangles' texels that are ink, for the whole car
# The atlas of a car with a livery printed in its body atlas, finest first (port_car tries them in turn when a car
# is over the size limits at the coarsest LODs): the host's own is 512 x 512, where the livery came out blocky.
LIVERY_ATLASES = ((1024, 1024), (1024, 512), None)
LIVERY_RELAXED_MDXN = 0x2C0000  # the largest VEHC known to load in game (research/spool-limits.md): for the first


def race_livery(gamedb, media: str) -> bool:
    """Whether the game database marks the car `HasRaceLivery` (FM3's has no such column: its `HasLivery`, which holds 66 of
    the 69 race-livery cars FM4 shares with it, and 49 road cars more: research/fm3.md)."""
    if not gamedb:
        return False
    try:
        db = sqlite3.connect(f"file:{gamedb}?mode=ro", uri=True)
        try:
            columns = {r[1] for r in db.execute("PRAGMA table_info(Data_Car)")}
            if "HasRaceLivery" in columns:
                query = "SELECT HasRaceLivery FROM Data_Car WHERE lower(MediaName) = lower(?)"
            else:  # FM3: HasLivery, or a Forza/Ultimate edition (CarTypeID 2: every one wears a livery; the TT RS has no flag)
                query = "SELECT HasLivery OR CarTypeID = 2 FROM Data_Car WHERE lower(MediaName) = lower(?)"
            row = db.execute(query, (media,)).fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return False
    return bool(row and row[0])


def _paint_subsections(sections, lods=None):
    for section in sections:
        for sub in section.subsections:
            if lods is not None and sub.lod not in lods:
                continue
            m = fm.resolve(section, sub)
            if m.role == fm.PAINT and m.family == fm.NODAMAGE and m.kind == "textured":
                yield section, sub, m


def paint_ink(sections, atlases: fm.AtlasCache, lods=None) -> float:
    """Share of the texels under the paint triangles (of the finest LOD that has paint) that
    are ink; 0 without a nodamage atlas."""
    try:
        width, height, rgba = atlases.get(fm.NODAMAGE)
    except (FileNotFoundError, OSError):
        return 0.0
    ink = (np.frombuffer(rgba, dtype=np.uint8).reshape(height, width, 4)[..., :3].min(axis=2) < INK_RGB).astype(
        np.uint8
    ) * 255
    found = list(_paint_subsections(sections, lods))
    if not found:
        return 0.0
    lod = (
        min(sub.lod for _, sub, _ in found if sub.lod > 0)
        if any(sub.lod > 0 for _, sub, _ in found)
        else found[0][1].lod
    )
    total = inked = 0.0
    for section, sub, m in found:
        if sub.lod != lod:
            continue
        pool = section.vertices_for(sub)
        for tri in sub.triangles():
            share, texels = _triangle_opaque(ink, [((u := m.uv(pool[i].uv0))[0] * width, u[1] * height) for i in tri])
            total += texels
            inked += share * texels
    return inked / total if total else 0.0


def bake_paint(sections, atlases: fm.AtlasCache, lods=None, min_ink: float = BAKE_MIN_INK):
    """(`sections` with every textured body-paint subsection renamed `dsf_livery~<technique>`,
    how many) when the car's paint triangles sit on ink (paint_ink); unchanged otherwise."""
    if paint_ink(sections, atlases, lods) < min_ink:
        return sections, 0
    out, count = [], 0
    for section in sections:
        subs = []
        for sub in section.subsections:
            if (lods is None or sub.lod in lods) and any(sub is s for _, s, _ in _paint_subsections([section], lods)):
                sub = dataclasses.replace(sub, material=fm.with_source(BAKE_TECHNIQUE, sub.material))
                count += 1
            subs.append(sub)
        out.append(dataclasses.replace(section, subsections=subs) if subs != section.subsections else section)
    return out, count


# A paint layer or a trim of a road car that is one fixed colour on the car, not the garage's paint: the colour as a flat `dsf_panel~RRGGBB` cell.
# (The smart fortwo's safety cell has a colour per paint: stripes.SECOND_COLOURS.)
FIXED_LAYERS = {
    # the Volt's lower skirts are mid-grey in the car's atlas, its other `plastic2` near black: the user wants them all black
    "che_volt_11": {"plastic2": "dsf_panel~0E0E10"},
}


def fixed_layers(sections, media: str, *, police: bool = False):
    """`sections` with the subsections of the car's FIXED_LAYERS on their flat colour; returns (sections, subsections changed).
    police: its trims only (the police livery paints the body itself)."""
    layers = FIXED_LAYERS.get(media.lower(), {})
    if police:
        layers = {k: v for k, v in layers.items() if not k.startswith("body")}
    if not layers:
        return sections, 0
    out, changed = [], 0
    for section in sections:
        subs = [
            dataclasses.replace(sub, material=layers[sub.material]) if sub.material in layers else sub
            for sub in section.subsections
        ]
        n = sum(1 for a, b in zip(section.subsections, subs) if a is not b)
        changed += n
        out.append(dataclasses.replace(section, subsections=subs) if n else section)
    return out, changed
