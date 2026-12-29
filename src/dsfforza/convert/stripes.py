"""Racing stripes: the stripe mask in the body paint's atlas texels, drawn as geometry.

Forza paints a stripe (the Ford GT's racing stripes and "FORD GT" lettering, the Boss 429's
bonnet stripe, ...) in the body shader: `lerp(PaintColor, StripeColor, mask)` with the mask
in the alpha channel of the `nodamage` atlas under the paint triangles' UV0, and the colour
per paint from `Combo_Colors_Exceptions.ColorStripe` (research/paint-re.md). DSF's paint
material samples a shared texture instead of the car's own, so it cannot draw a mask.

Here the mask becomes geometry, as alpha-tested decals do (cutout.py): for a car the game
database marks as striped, each body-paint subsection whose triangles reach the mask gets a
sibling subsection `dsf_stripe~RRGGBB`. The cut-out step trims the sibling to the mask and
lifts it cutout.STRIPE_LIFT off the paint; Texturing draws it as one flat colour cell.

DSF has one palette per car and no stripe channel, so one stripe colour serves every paint:
the colour most of the car's factory paints use for their stripe (`stripe_colour`; see STRIPE_COLOUR_CARS for the cars that have one whatever they say).
"""

from __future__ import annotations

import dataclasses
import sqlite3

import numpy as np

from dsfforza.convert import forza_materials as fm
from dsfforza.convert import livery

TECHNIQUE = "dsf_stripe"
MIN_TEXELS = 16  # stripe texels a subsection needs under its triangles to get a sibling


def stripe_name(rgb: tuple[int, int, int]) -> str:
    return f"{TECHNIQUE}{fm.SOURCE_SUFFIX}{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


def colour_of(name: str) -> tuple[int, int, int, int]:
    """(r, g, b, 255) of a `dsf_stripe~RRGGBB` technique."""
    hexed = fm.technique_source(name)
    return int(hexed[0:2], 16), int(hexed[2:4], 16), int(hexed[4:6], 16), 255


# Cars whose stripe has one colour whatever the game database lists for most of their paints: the Corvette Grand Sport is known by its white
# stripes and hash marks (grey on six paints, white on five, red, silver); the Audi R8's side blades are black like the other Audis' (the
# database says silver, and the blade and the wing came out white)
STRIPE_COLOUR_CARS = {
    "bug_veyron_09": (14, 14, 15),  # (forza_materials.INVERTED_STRIPE_CARS: the black part is the fixed one)
    "che_corvettegs_10": (255, 255, 255),
    "che_corvettegsc_10": (255, 255, 255),
    "aud_r8_08": (14, 14, 15),
    "for_shelbygt500_13": (
        220,
        220,
        220,
    ),  # silver (0xDCDCDC, one of its paints' stripes; the most common, near-black, hid on dark paints)
    "for_shelbygt500lce_13": (220, 220, 220),  # (the database lists none for the Launch Edition)
    "she_gt500_07": (
        240,
        240,
        240,
    ),  # its stripes are white in the car's texture and in the game's pictures (the database lists grey, #646464)
    "mas_mc12_04": (
        29,
        64,
        112,
    ),  # the navy of the lower body, sides and tail in its texture (alpha mask, no HasStripe in the database, so the lower body took the white paint: the car is white over navy)
}


# Those of them whose mask is a panel of that colour on every paint, not a stripe: the database's colour per paint (per_paint) does not reach it.
# (The R8's blades: silver by the database, so on a white or a silver car they looked like the body.)
FIXED_PANEL_CARS = frozenset({"aud_r8_08"})


# Cars whose stripe mask is a paint split, not a stripe: without it the car is another car (the MC12's navy lower body, sides and tail). When a
# build is over the size limits, the full entry (traffic, other views, the garage) takes a coarser LOD before it gives up their stripes
# (port_car; other cars' decals and stripes give way first).
STRIPE_IS_PAINT = frozenset({"mas_mc12_04"})


# Cars whose own texture masks a black panel that is not the stripe, and its colour. The 2013 GT500's is its tail panel, between the lamps;
# its stripe is not in the texture (stripe_text.copy_2010_3d lays it on), so what the texture masks on the trunk is the panel. By the
# trunk's rear face the strip above it, with the SHELBY lettering, was black too (the user, 2026-12-27).
STRIPE_PANELS = {"for_shelbygt500_13": (14, 14, 15), "for_shelbygt500lce_13": (14, 14, 15)}


def _panel_split(section, sub, m: fm.SubMaterial, car_dir):
    """(the subsection's triangles that are its panel, the others): on the trunk, masked in the car's own texture (STRIPE_PANELS)."""
    if not section.name.lower().startswith("trunk"):
        return [], list(sub.triangles())
    width, height, rgba = fm._decoded(fm.texture_path(car_dir, m.family, False))
    pool = section.vertices_for(sub)
    panel, rest = [], []
    for tri in sub.triangles():
        u, v = np.mean([m.uv(pool[i].uv0) for i in tri], axis=0) % 1.0
        masked = rgba[4 * (int(v * height) * width + int(u * width)) + 3] >= 128
        (panel if masked else rest).append(tri)
    return panel, rest


def stripe_colour(gamedb, media: str) -> tuple[int, int, int] | None:
    """The stripe colour most of the car's factory paints use, or None when the game
    database gives the car no stripe. `ColorStripe` is an integer 0xRRGGBB (16777215 = white),
    read as `Combo_Colors.RGB` is (paint.forza_colours); ties go to the first paint."""
    if media.lower() in STRIPE_COLOUR_CARS:
        return STRIPE_COLOUR_CARS[media.lower()]
    try:
        db = sqlite3.connect(f"file:{gamedb}?mode=ro", uri=True)
        try:
            row = db.execute("SELECT Id FROM Data_Car WHERE lower(MediaName) = lower(?)", (media,)).fetchone()
            rows = (
                db.execute(
                    "SELECT HasStripe, ColorStripe FROM Combo_Colors_Exceptions WHERE Ordinal = ? ORDER BY Sequence",
                    (row[0],),
                ).fetchall()
                if row
                else []
            )
        finally:
            db.close()
    except sqlite3.Error:
        return None
    votes: dict[int, int] = {}
    for has, raw in rows:
        if not has:
            continue
        try:
            value = int(raw) & 0xFFFFFF
        except (ValueError, TypeError):
            continue
        votes[value] = votes.get(value, 0) + 1
    if not votes:
        return None
    best = max(votes.items(), key=lambda kv: kv[1])[0]  # max keeps the first of equal counts
    return (best >> 16) & 255, (best >> 8) & 255, best & 255


_WHITE, _BLACK, _DARK, _RED = (240, 240, 240), (14, 14, 16), (0x49, 0x4F, 0x4D), (0xEF, 0x24, 0x27)
_GRAND_SPORT = {
    0xA22E2F: (_WHITE, _DARK),
    0xAF2E2F: (_WHITE, _DARK),
    0xFAFAFA: (_DARK, _RED),
    0x050505: (_WHITE, _RED),
    0x050005: (_WHITE, _RED),
    0xE3A900: (_WHITE, _DARK),
    0x026BBA: (_WHITE, _DARK),
    0x951A1D: (_WHITE, _DARK),
    0x97A1B8: (_DARK,),
    0x434552: (_WHITE,),
}
# Cars whose second colour is chosen for each paint, {paint: its second colours, a palette entry each} (the user, 2026-12-28: light on dark paints,
# dark on light ones, bright ones both). The smart's is its safety cell (`body_3`, all of it masked in the texture; the car's data has one colour
# for it). The Grand Sport's stripes are of the game database's own pairs (Combo_Colors_Exceptions; 20 with its greys, the palette holds 16);
# one white for all of them was lost on the white car.
SECOND_COLOURS = {
    "sma_fortwo_12": {
        0x73AECF: (_WHITE, _BLACK),
        0xB0BD75: (_WHITE, _BLACK),
        0xBF190F: (_WHITE, _BLACK),
        0x212121: (_WHITE,),
        0x8C8A85: (_WHITE,),
        0xE0E6ED: (_BLACK,),
        0xEDF2F5: (_BLACK,),
    },
    "che_corvettegs_10": _GRAND_SPORT,
    "che_corvettegsc_10": _GRAND_SPORT,
}


def second_colours(gamedb, media: str) -> dict[int, tuple] | None:
    """{paint sequence: its second colours} of a SECOND_COLOURS car, for paint.forza_colours: all of them on the first row of a paint, none on
    its repeats. None for the other cars, and for a car with a paint the table does not have."""
    table = SECOND_COLOURS.get(media.lower())
    if table is None or not gamedb:
        return None
    db = sqlite3.connect(f"file:{gamedb}?mode=ro", uri=True)
    try:
        rows = db.execute(
            "SELECT k.Sequence, k.RGB FROM Combo_Colors k JOIN Data_Car c ON c.Id = k.Ordinal WHERE lower(c.MediaName) = lower(?) "
            "ORDER BY k.Sequence",
            (media,),
        ).fetchall()
    finally:
        db.close()
    out, seen = {}, set()
    for sequence, rgb in rows:
        rgb &= 0xFFFFFF
        if rgb not in table:
            return None
        out[sequence] = () if rgb in seen else table[rgb]
        seen.add(rgb)
    return out or None


# TODO(fit): all three chosen, not derived. Forza picks the route per draw with StripeColor.w, and where it gets that value is not decoded yet
# (research/livery-next.md, "Stripe colour per paint").
PLAIN_STRIPE = 0.85  # share of the masked texels that must be near their median for the stripe to be of one colour
PLAIN_TEXELS = 1024  # masked texels under the body: fewer show no stripe, and its colours would be repeat paints (roster: 21, 64, 313, then 2,282)
PLAIN_REACH = 48  # ... near: this many levels in each channel


# {paint: its stripe} of cars whose stripes are not the database's on every paint, for per_paint. The 2007 GT500's: the database's own white, and blue
# on the white car, in place of its grey ones (the user, 2026-12-29).
_GT500_WHITE = (0xF6, 0xF6, 0xF6)
PAINT_STRIPES = {
    "she_gt500_07": {
        0xC20101: _GT500_WHITE,
        0x010F58: _GT500_WHITE,
        0xF6F6F6: (0x01, 0x0F, 0x58),
        0x050505: _GT500_WHITE,
        0x333333: _GT500_WHITE,
        0x646464: _GT500_WHITE,
        0xFB8604: _GT500_WHITE,
    },
}


def per_paint(gamedb, media: str, sections, atlases: fm.AtlasCache) -> dict[int, tuple[int, int, int] | None] | None:
    """{paint sequence: its stripe's colour, None for a paint without one} of a car whose stripe Forza draws in one colour per paint
    (Combo_Colors_Exceptions), for paint.forza_colours; None for the other cars. Forza's body shader (FH1 0x7a3e8) then draws the masked texels in
    StripeColor and not in the texture's own colours, so a car whose texture has a stripe of several colours (the GTO Judge's) keeps it, and
    one with an inverted mask (INVERTED_STRIPE_CARS) stays as it was."""
    from PIL import Image, ImageDraw

    if media.lower() in fm.INVERTED_STRIPE_CARS or media.lower() in FIXED_PANEL_CARS:
        return None
    try:
        db = sqlite3.connect(f"file:{gamedb}?mode=ro", uri=True)
        try:
            rows = db.execute(
                "SELECT k.Sequence, k.RGB, e.HasStripe, e.ColorStripe FROM Combo_Colors k JOIN Data_Car c ON c.Id = k.Ordinal LEFT JOIN "
                "Combo_Colors_Exceptions e ON e.Ordinal = k.Ordinal AND e.Sequence = k.Sequence WHERE lower(c.MediaName) = lower(?)",
                (media,),
            ).fetchall()
        finally:
            db.close()
        width, height, rgba = atlases.get(fm.NODAMAGE)
    except (sqlite3.Error, FileNotFoundError, OSError):
        return None
    if not any(has for _, _, has, _ in rows):
        return None
    covered = Image.new("L", (width, height), 0)
    draw = ImageDraw.Draw(covered)
    lods = [sub.lod for s in sections for sub in s.subsections if sub.lod > 0]
    for section in sections:
        if section.name.lower().startswith("mirror"):  # a cap of one colour, not the stripe (_texture_colour)
            continue
        for sub in section.subsections:
            m = fm.resolve(section, sub) if sub.lod == min(lods) and sub.material.lower().startswith("body") else None
            if m is not None and m.family == fm.NODAMAGE:
                pool = section.vertices_for(sub)
                for tri in sub.triangles():
                    draw.polygon([((u := m.uv(pool[i].uv0))[0] * width, u[1] * height) for i in tri], fill=1)
    texels = np.frombuffer(bytes(rgba), dtype=np.uint8).reshape(height, width, 4)
    on = texels[(np.array(covered) > 0) & (texels[..., 3] >= 128)][:, :3].astype(int)
    if len(on) < PLAIN_TEXELS or (np.abs(on - np.median(on, 0)).max(1) <= PLAIN_REACH).mean() < PLAIN_STRIPE:
        return None
    colours, chosen = {}, PAINT_STRIPES.get(media.lower(), {})
    for sequence, paint_rgb, has, raw in rows:
        value = int(raw or 0) & 0xFFFFFF
        own = ((value >> 16) & 255, (value >> 8) & 255, value & 255)
        colours[sequence] = chosen.get(int(paint_rgb) & 0xFFFFFF, own) if has else None
    return colours


def _texture_colour(section, sub, m: fm.SubMaterial, rgba: bytes, width: int, height: int):
    """The mean colour of the masked texels in the box of the paint triangles' UV0 (None where there are none): what a part whose UV lies on
    fixed-colour texels, not on a stripe, really is."""
    pool = section.vertices_for(sub)
    uvs = np.array([m.uv(pool[i].uv0) for tri in sub.triangles() for i in tri], dtype=float)
    if not len(uvs):
        return None
    x0, y0 = (max(0, int(np.floor(v))) for v in (uvs[:, 0].min() * width, uvs[:, 1].min() * height))
    x1, y1 = (
        min(n, int(np.ceil(v)) + 1) for v, n in ((uvs[:, 0].max() * width, width), (uvs[:, 1].max() * height, height))
    )
    crop = np.frombuffer(rgba, dtype=np.uint8).reshape(height, width, 4)[y0:y1, x0:x1]
    on = crop[..., 3] >= 128
    return tuple(int(v) for v in crop[on][:, :3].mean(0)) if on.any() else None


def _reaches_mask(section, sub, m: fm.SubMaterial, alpha: np.ndarray) -> bool:
    """Whether the paint triangles' UV0 lands on at least MIN_TEXELS of stripe mask."""
    height, width = alpha.shape
    pool = section.vertices_for(sub)
    total = 0
    for tri in sub.triangles():
        share, texels = livery._triangle_opaque(
            alpha, [((u := m.uv(pool[i].uv0))[0] * width, u[1] * height) for i in tri]
        )
        total += round(share * texels)
        if total >= MIN_TEXELS:
            return True
    return False


def add_stripes(sections, atlases: fm.AtlasCache, rgb: tuple[int, int, int], lods=None, only_mirrors: bool = False):
    """`sections` with a `dsf_stripe~RRGGBB` sibling beside every body-paint subsection that
    reaches the stripe mask (at `lods`, None: all). only_mirrors: just the mirrors and the panels of STRIPE_PANELS (a baked stripe,
    stripe_plate.py, and a stripe per paint leave them their own geometry). Returns (sections, report)."""
    try:
        width, height, rgba = atlases.stripe_mask(fm.NODAMAGE)
    except (FileNotFoundError, OSError):
        return sections, {}
    alpha = np.frombuffer(rgba, dtype=np.uint8)[3::4].reshape(height, width)
    name = stripe_name(rgb)
    car_dir = getattr(atlases, "car_dir", None)
    panel = STRIPE_PANELS.get(car_dir.name.lower()) if car_dir is not None else None
    out, report = [], {}
    for section in sections:
        extra = []
        panels_only = only_mirrors and not section.name.lower().startswith("mirror")
        if panels_only and panel is None:
            out.append(section)
            continue
        for sub in section.subsections:
            if sub.material.startswith(TECHNIQUE) or (lods is not None and sub.lod not in lods):
                continue
            m = fm.resolve(section, sub)
            if m.role != fm.PAINT or m.family != fm.NODAMAGE or m.kind != "textured":
                continue
            if _reaches_mask(section, sub, m, alpha):
                # a mirror's UV is a cap, not a stripe: it takes the colour of the texture under it (the GT500's mirrors are black, in the stripe's grey they were not)
                own = (
                    _texture_colour(section, sub, m, rgba, width, height)
                    if section.name.lower().startswith("mirror")
                    else None
                )
                parts = [] if panels_only else [(sub, stripe_name(own) if own else name)]
                if panel is not None and own is None:
                    on_panel, rest = _panel_split(section, sub, m, car_dir)
                    if on_panel:
                        parts = (
                            [(dataclasses.replace(sub, index_type=4, indices=[i for t in rest for i in t]), name)]
                            if rest and not panels_only
                            else []
                        )
                        parts.append(
                            (
                                dataclasses.replace(sub, index_type=4, indices=[i for t in on_panel for i in t]),
                                stripe_name(panel),
                            )
                        )
                for part, material in parts:
                    top = dataclasses.replace(part, material=material)
                    # a second copy of the pieces just under it (cutout.BACKING_LIFT): where the top layer has a pinhole at a T-junction
                    # of its pieces (a pixel of paint in the black), the ray lands on this one instead
                    under = dataclasses.replace(top)
                    under.backing = True
                    extra += [under, top]
                report[section.name] = report.get(section.name, 0) + 1
        out.append(dataclasses.replace(section, subsections=[*section.subsections, *extra]) if extra else section)
    return out, report


# --- badges and lettering over a stripe ---------------------------------------------------------------------------------------------------

MARK_MATERIALS = ("emblem", "badge")  # the car's own badges and lettering: geometry standing a few mm off the paint
MARK_LIFT = 0.008  # m: a mark under a stripe stands this far out of the paint (the stripe lies cutout.STRIPE_LIFT, 4 mm, off it)
MARK_REACH = 0.06  # m: a mark triangle this close to a paint triangle under the mask is under the stripe


def _covered(sections, atlases: fm.AtlasCache, lods) -> dict[int, np.ndarray]:
    """{lod: centroids (n, 3) of the body-paint triangles whose centre is under the stripe mask}."""
    width, height, rgba = atlases.stripe_mask(fm.NODAMAGE)
    alpha = np.frombuffer(rgba, dtype=np.uint8)[3::4].reshape(height, width)
    out: dict[int, list] = {}
    for section in sections:
        for sub in section.subsections:
            if sub.material.startswith(TECHNIQUE) or (lods is not None and sub.lod not in lods):
                continue
            m = fm.resolve(section, sub)
            if m.role != fm.PAINT or m.family != fm.NODAMAGE or m.kind != "textured":
                continue
            pool = section.vertices_for(sub)
            for t in sub.triangles():
                uv = np.mean([m.uv(pool[i].uv0) for i in t], axis=0)
                x, y = int(np.clip(uv[0] * width, 0, width - 1)), int(np.clip(uv[1] * height, 0, height - 1))
                if alpha[y, x] >= 128:
                    out.setdefault(sub.lod, []).append(np.mean([pool[i].position for i in t], axis=0))
    return {lod: np.array(c, dtype=float) for lod, c in out.items()}


def lift_marks(sections, atlases: fm.AtlasCache, lods=None):
    """`sections` with the badges and lettering (MARK_MATERIALS) that lie under a racing stripe lifted MARK_LIFT off the paint, so that the stripe laid
    across them does not hide them (the Mustangs' SHELBY on the boot lid, the Ford GT's front lettering; in Forza they are geometry over the painted
    stripe). The lifted triangles go in a section of their own (a section's vertices are shared by all its subsections), named after the section
    and `Marks`; the rest of the mark stays as it is."""
    try:
        covered = _covered(sections, atlases, lods)
    except (FileNotFoundError, OSError):
        return sections
    if not covered:
        return sections
    out, extra = [], []
    for section in sections:
        kept, verts, subs, changed = [], [], [], False
        for sub in section.subsections:
            under = covered.get(sub.lod)
            if sub.material not in MARK_MATERIALS or under is None or not sub.triangles():
                kept.append(sub)
                continue
            pool = section.vertices_for(sub)
            rest, lifted = [], []
            for t in sub.triangles():
                c = np.mean([pool[i].position for i in t], axis=0)
                (lifted if np.linalg.norm(under - c, axis=1).min() < MARK_REACH else rest).append(t)
            if not lifted:
                kept.append(sub)
                continue
            changed = True
            if rest:
                kept.append(dataclasses.replace(sub, index_type=4, indices=[i for t in rest for i in t]))
            index, idx = {}, []
            for t in lifted:
                for i in t:
                    if i not in index:
                        index[i] = len(verts)
                        v = pool[i]
                        verts.append(
                            dataclasses.replace(
                                v,
                                position=tuple(
                                    float(p + MARK_LIFT * n) for p, n in zip(v.position, v.normal, strict=True)
                                ),
                            )
                        )
                    idx.append(index[i])
            subs.append(dataclasses.replace(sub, index_type=4, indices=idx))
        out.append(dataclasses.replace(section, subsections=kept) if changed else section)
        if subs:
            extra.append(
                dataclasses.replace(
                    section, name=section.name + "Marks", lod_vertices=verts, lod0_vertices=verts, subsections=subs
                )
            )
    return [*out, *extra]
