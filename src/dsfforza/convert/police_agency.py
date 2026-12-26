"""The other agencies of the police pack: the CHP's highway-patrol badge for the regular cars, the FBI's black car with a
blue stripe and its slicktop lights for the interceptors (the SFPD star and lightbar stay on the base-game-like cars; see
police.agency_of). Everything is flat-colour geometry on the car, like the SFPD star (police.py): the logo and the lettering
are drawn here with PIL (a font of the machine for the letters) and cut to triangles (cutout.mask_triangles).
"""

from __future__ import annotations

import math

import numpy as np

from dsfforza.convert import police as P

# --- the CHP badge -----------------------------------------------------------------------------------------------------
GOLD = (212, 160, 48)
GOLD_EDGE = (150, 104, 24)
CHP_BLUE = (24, 84, 140)
CREAM = (232, 224, 196)
CHP_WIDTH = 0.80  # m, the badge's width on the door (the arched lettering included)
CHP_PX = 360  # the badge's picture, pixels across
CHP_DECAL_UP = 2

FBI_BLUE = (20, 52, 168)
FBI_LINE = (190, 192, 200)  # the thin silver line under the stripe
FBI_TEXT = (240, 240, 244)
STRIPE_HEIGHT = 0.085  # m
LINE_HEIGHT = 0.014
LINE_GAP = 0.012


def _font(size: int):
    from PIL import ImageFont

    for name in ("arialbd.ttf", "Arial Bold.ttf", "DejaVuSans-Bold.ttf", "LiberationSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size)


def _arch_text(draw_img, text, centre, radius, size, start_deg, end_deg, fill=255):
    """`text` along an arc over `centre` (letters upright to the arc, left to right), from start to end degrees."""
    from PIL import Image, ImageDraw

    font = _font(size)
    n = len(text)
    for i, ch in enumerate(text):
        if ch == " ":
            continue
        a = math.radians(start_deg + (end_deg - start_deg) * (i + 0.5) / n)  # 0 = straight up
        tile = Image.new("L", (size * 2, size * 2), 0)
        ImageDraw.Draw(tile).text((size, size), ch, font=font, fill=fill, anchor="mm")
        tile = tile.rotate(-math.degrees(a), resample=Image.BICUBIC)
        cx, cy = centre[0] + radius * math.sin(a), centre[1] - radius * math.cos(a)
        draw_img.paste(tile, (int(cx - size), int(cy - size)), tile)


def chp_layers():
    """[(mask (numpy bool, padded), rgb, lift)] of the highway patrol badge: a gold star with a blue ring and a cream seal,
    the words HIGHWAY PATROL arched over it. Drawn at CHP_PX x (0.58 CHP_PX)."""
    from PIL import Image, ImageDraw

    w, h = CHP_PX * CHP_DECAL_UP, int(CHP_PX * 0.58) * CHP_DECAL_UP
    cx, cy = w * 0.5, h * 0.64
    r = h * 0.34

    def canvas():
        return Image.new("L", (w, h), 0)

    def star(radius, inner):
        pts = []
        for k in range(14):
            a = math.pi * k / 7 - math.pi / 2
            rr = radius if k % 2 == 0 else inner
            pts.append((cx + rr * math.cos(a), cy + rr * math.sin(a)))
        return pts

    gold = canvas()
    ImageDraw.Draw(gold).polygon(star(r, r * 0.55), fill=255)
    edge = canvas()
    ImageDraw.Draw(edge).polygon(star(r, r * 0.55), fill=255)
    ImageDraw.Draw(edge).polygon(star(r * 0.9, r * 0.5), fill=0)
    ring = canvas()
    ImageDraw.Draw(ring).ellipse((cx - r * 0.56, cy - r * 0.56, cx + r * 0.56, cy + r * 0.56), fill=255)
    seal = canvas()
    ImageDraw.Draw(seal).ellipse((cx - r * 0.40, cy - r * 0.40, cx + r * 0.40, cy + r * 0.40), fill=255)
    text = canvas()
    _arch_text(text, "HIGHWAY PATROL", (cx, cy), r * 1.22, int(h * 0.17), -64, 64)
    # the letters are gold on the door; they and the star are one gold layer
    gold = Image.fromarray(np.maximum(np.asarray(gold), np.asarray(text)))

    def mask(img):
        return np.pad(np.asarray(img) >= 128, 1)

    ink = mask(gold)
    return [
        (ink, GOLD, 0.006),
        (mask(edge), GOLD_EDGE, 0.0075),
        (mask(ring), CHP_BLUE, 0.009),
        (mask(seal), CREAM, 0.0105),
    ]


def decals(sections, lods, frame, name, layers, size, centre, paint_x, sides=(1, -1)):
    """A flat picture on the door side(s): layers [(mask, rgb, lift)], `size` m across, its middle at `centre`
    (z, y). Side +1 reads left to right toward the rear, -1 the other way round (the car's front is at -z)."""
    from dsfforza.convert import cutout

    h, w = layers[0][0].shape
    per_px = size / max(1, w)
    zc, yc = centre
    groups: dict = {}
    for mask, rgb, lift in layers:
        tris, _ = cutout._fork_mask_triangles(mask.tolist(), 0.0, 0.0, 0.8 * CHP_DECAL_UP)
        for sign in sides:
            x_out = sign * (paint_x[sign] + lift)
            for tri in tris:
                pts = []
                for px, py in tri:
                    pts.append((x_out, yc - (py - h / 2) * per_px, zc + (-sign) * (px - w / 2) * per_px))
                normal = (float(sign), 0.0, 0.0)
                a, b, c = np.array(pts)
                if np.dot(np.cross(b - a, c - a), normal) < 0:
                    pts = [pts[0], pts[2], pts[1]]
                groups.setdefault(rgb, []).append((tuple(pts), normal))
    return P._grouped_section(name, groups, lods, sections, lambda lod: lod <= P.STAR_LOD_MAX)


def text_layers(text, px=64):
    """One white layer of `text`, tight to its letters."""
    from PIL import Image, ImageDraw

    font = _font(px * CHP_DECAL_UP)
    box = font.getbbox(text)
    img = Image.new("L", (box[2] + 4, box[3] + 4), 0)
    ImageDraw.Draw(img).text((2, 2), text, font=font, fill=255)
    arr = np.asarray(img) >= 128
    rows, cols = np.flatnonzero(arr.any(1)), np.flatnonzero(arr.any(0))
    return [(np.pad(arr[rows[0] : rows[-1] + 1, cols[0] : cols[-1] + 1], 1), FBI_TEXT, 0.007)]


def chp_badge(sections, lods, frame, paint_x):
    zc, yc = (frame.get("door_centre") or (frame["door_seeds"][0], (frame["door"][2] + frame["door"][3]) / 2 + 0.03))[
        :2
    ]
    return decals(sections, lods, frame, "police_star", chp_layers(), CHP_WIDTH, (zc, yc), paint_x)


# --- the FBI livery ----------------------------------------------------------------------------------------------------
SKIP_SURFACE = ("glass", "wheel", "tire", "tyre", "mirror", "police_", "light", "lamp", "brake", "interior")
STRIPE_LIFT = 0.005  # m: the strip stands this far out of the body
STRIPE_PITCH = 0.03  # m along the car between two samples of the surface
STRIPE_STEP = (
    0.03  # m: a surface that jumps more than this between two samples is a gap (an arch, a shut line), not a strip
)


def side_surface(sections, zs, ys, sign):
    """The body's outermost x (on the side `sign`) at the points (zs[i], ys[i]) looking along x: NaN where none."""
    zs, ys = np.asarray(zs, float), np.asarray(ys, float)
    out = np.full(len(zs), np.nan)
    z0, z1, y0, y1 = zs.min() - 0.02, zs.max() + 0.02, ys.min() - 0.02, ys.max() + 0.02
    for sec in sections:
        name = sec.name.lower()
        if any(k in name for k in SKIP_SURFACE):
            continue
        for sub in sec.subsections:
            if sub.lod != 1:
                continue
            pool = sec.vertices_for(sub)
            for tri in sub.triangles():
                a, b, c = (np.array(pool[i].position) for i in tri)
                if min(a[0], b[0], c[0]) * sign < 0.3:
                    continue
                zmin, zmax = min(a[2], b[2], c[2]), max(a[2], b[2], c[2])
                ymin, ymax = min(a[1], b[1], c[1]), max(a[1], b[1], c[1])
                if zmax < z0 or zmin > z1 or ymax < y0 or ymin > y1:
                    continue
                d = (b[1] - c[1]) * (a[2] - c[2]) + (c[2] - b[2]) * (a[1] - c[1])  # barycentric in the (z, y) plane
                if abs(d) < 1e-12:
                    continue
                l1 = ((b[1] - c[1]) * (zs - c[2]) + (c[2] - b[2]) * (ys - c[1])) / d
                l2 = ((c[1] - a[1]) * (zs - c[2]) + (a[2] - c[2]) * (ys - c[1])) / d
                l3 = 1 - l1 - l2
                inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
                if inside.any():
                    x = (l1 * a[0] + l2 * b[0] + l3 * c[0]) * sign
                    out[inside] = np.fmax(out[inside], x[inside])
    return out * sign


def surface_strip(sections, z_from, z_to, y_lo, y_hi, sign):
    """Triangles ((a, b, c), normal) of a strip lying on the body's side surface between the two lines y_lo(z), y_hi(z)
    (callables), z_from to z_to: sampled on the surface every STRIPE_PITCH and left out where the surface is not there."""
    n = max(2, int(abs(z_to - z_from) / STRIPE_PITCH))
    zs = np.linspace(z_from, z_to, n + 1)
    lo = np.array([y_lo(z) for z in zs])
    hi = np.array([y_hi(z) for z in zs])
    x_lo = side_surface(sections, zs, lo, sign)
    x_hi = side_surface(sections, zs, hi, sign)
    tris = []
    for i in range(n):
        xs = [x_lo[i], x_hi[i], x_hi[i + 1], x_lo[i + 1]]
        if not np.isfinite(xs).all() or max(abs(x_lo[i] - x_lo[i + 1]), abs(x_hi[i] - x_hi[i + 1])) > STRIPE_STEP:
            continue
        quad = [
            (x_lo[i] + sign * STRIPE_LIFT, lo[i], zs[i]),
            (x_hi[i] + sign * STRIPE_LIFT, hi[i], zs[i]),
            (x_hi[i + 1] + sign * STRIPE_LIFT, hi[i + 1], zs[i + 1]),
            (x_lo[i + 1] + sign * STRIPE_LIFT, lo[i + 1], zs[i + 1]),
        ]
        normal = (float(sign), 0.0, 0.0)
        for tri in ((quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])):
            a, b, c = (np.array(q) for q in tri)
            if np.dot(np.cross(b - a, c - a), normal) < 0:
                tri = (tri[0], tri[2], tri[1])
            tris.append((tri, normal))
    return tris


def surface_at(sections, z, y, fallback, span=0.12):
    """{sign: the body's outermost |x| on that side along z - span .. z + span at height y}: a flat decal must clear the
    highest point of the surface it lies over. The fallback where there is no surface."""
    zs = np.linspace(z - span, z + span, 7)
    out = {}
    for sign in (1, -1):
        x = side_surface(sections, zs, np.full(len(zs), y), sign)
        x = x[np.isfinite(x)]
        out[sign] = float(np.abs(x).max()) if len(x) else fallback[sign]
    return out


def fbi_livery(sections, lods, frame, paint_x):
    """(sections, extra sections, triangles): a blue stripe with a thin silver line under it along both sides, laid on the
    body's surface, and the lettering on and under it. The body stays black."""
    z_lo, z_hi = P._extent(sections, 2)  # the front is at -z
    length = z_hi - z_lo
    _, _, sill, belt = frame["door"]
    yc = sill + 0.62 * (belt - sill)
    zf, zr = z_lo + 0.20 * length, z_hi - 0.22 * length
    half = STRIPE_HEIGHT / 2
    taper = lambda z: 0.55 + 0.45 * min(1.0, (z - zf) / max(1e-3, 0.4 * (zr - zf)))  # the stripe narrows at the front  # noqa: E731
    groups: dict = {}
    for sign in (1, -1):
        stripe = surface_strip(sections, zf, zr, lambda z: yc - half * taper(z), lambda z: yc + half * taper(z), sign)
        y_line = lambda z: yc - half * taper(z) - LINE_GAP  # noqa: E731
        line = surface_strip(sections, zf + 0.05, zr, lambda z, y_line=y_line: y_line(z) - LINE_HEIGHT, y_line, sign)
        groups.setdefault(FBI_BLUE, []).extend(stripe)
        groups.setdefault(FBI_LINE, []).extend(line)
    extra = []
    sec = P._grouped_section("police_stripe", groups, lods, sections)
    if sec is not None:
        extra.append(sec)
    door_z = (frame["door"][0] + frame["door"][1]) / 2
    # lettering: each side its own words on the stripe at the door's front edge, the unit number low on the door
    zw = frame["door"][0] + 0.28
    for sign, word in ((1, "PURSUIT"), (-1, "HWY CMD")):
        sec = decals(
            sections,
            lods,
            frame,
            f"police_word{'p' if sign > 0 else 'm'}",
            text_layers(word),
            0.24,
            (zw, yc),
            surface_at(sections, zw, yc, paint_x),
            sides=(sign,),
        )
        if sec is not None:
            extra.append(sec)
    sec = decals(
        sections,
        lods,
        frame,
        "police_unit",
        text_layers("C790"),
        0.18,
        (door_z + 0.10, sill + 0.14),
        surface_at(sections, door_z + 0.10, sill + 0.14, paint_x, 0.10),
    )
    if sec is not None:
        extra.append(sec)
    return sections, extra, sum(len(v) for v in groups.values())


# --- slicktop lights ---------------------------------------------------------------------------------------------------
RED = (230, 20, 20)
BLUE = (20, 40, 230)
# per module (the vanilla bar's six, police.SIREN_SPECS): where it stands as (end, x as a share of the roof's half width,
# facing z sign) - the front pair and the outer corners behind the windscreen, the rear pair behind the back glass
SLICK_MODULES = {
    0: ("front", -0.52, -1.0),
    2: ("front", -0.17, -1.0),
    3: ("front", 0.17, -1.0),
    5: ("front", 0.52, -1.0),
    1: ("rear", -0.30, 1.0),
    4: ("rear", 0.30, 1.0),
}
SLICK_DROP = 0.13  # m under the roof line (behind the glass)
SLICK_INSET = 0.03  # m in from the roof's end


def slicktop(sections, lods, frame):
    """The slicktop's lights: small lenses inside the windscreen top and the back glass, no bar on the roof. Same return as
    police.lightbar: (sections police_siren0..5, siren dicts) or None."""
    zf, zr = min(frame["z_ws"], frame["z_rg"]), max(frame["z_ws"], frame["z_rg"])
    half = min(frame["half"], 0.62)
    out, sirens = [], []
    for module, (end, share, face) in sorted(SLICK_MODULES.items()):
        z = zf + SLICK_INSET if end == "front" else zr - SLICK_INSET
        x = -share * half  # Forza space: the vanilla bar's x turned about y
        _, flags, _ = P.SIREN_SPECS[module]
        rgb = RED if P.SIREN_SPECS[module][0] < 0 else BLUE
        y = frame["roof_y"] - SLICK_DROP
        tris = P._box(x - 0.045, x + 0.045, y - 0.012, y + 0.012, z - 0.012, z + 0.012)
        section = P._grouped_section(f"police_siren{module}", {("siren", P._quant(rgb)): tris}, lods, sections)
        if section is None:
            continue
        out.append(section)
        sirens.append(
            {"section": f"police_siren{module}", "position": (x, y, z), "direction": (0.0, 0.0, face), "flags": flags}
        )
    return (out, sirens) if out else None
