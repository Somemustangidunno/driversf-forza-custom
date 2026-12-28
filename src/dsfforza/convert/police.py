"""SFPD police version of a car (`--police`), made to look like the game's own police cars (the Crown Victoria,
Charger and Corvette cops): a black body, white doors and roof panel, the "BAY AREA POLICE" star on both
doors, and the game's own roof lightbar.

DSF's paint is one colour per car (the palette), so every white or black part is geometry on the car's own
mesh in flat colour (technique `dsf_panel~RRGGBB`, the racing stripes' cell), in Forza's frame (x across, y up,
front at -z): the paint triangles over the door and roof area, cut to its edges, move to white panels; the star
is a black and a white layer cut from the game's own badge picture (cutout.mask_triangles); the lightbar is the
vanilla cop's, taken from its model (the siren lamps' box) and coloured per triangle from its texture. The
vanilla pieces are read from the game's archive the first time and kept in out/cache/police/.
"""

from __future__ import annotations

import dataclasses
import json
import math
import re

import numpy as np

from dsfforza import REPO
from dsfforza.convert import forza_materials as fm
from dsfforza.formats import carbin

TECHNIQUE = "dsf_panel"
WHITE = (236, 236, 240)
BLACK = (14, 14, 16)  # the body paint (a one-colour palette)
STAR_FILL = (10, 12, 20)
DOOR_STAND = 0.03  # m: a triangle this far out of the door's skin is a flare, not the door
_wall_facing = (
    None  # the car being livered's own SIDE_FACING for the door and the shapes (CAR_TWEAKS "wall_facing"), set by apply
)
SIDE_FACING = 0.3  # |normal.x| of a door triangle (a door's top curves in with the roof line)
KINDS = (
    "regular",
    "interceptor",
    "suv",
    "interceptor-suv",
    "noroof",
)  # the livery: SUVs have both doors, regulars a roof (noroof: a regular car with a black one)
ROOF_FACING = 0.55  # normal.y of a roof triangle
SILL = 0.22  # m above the car's lowest point
SIDE_GLASS = re.compile(r"^glass[lr][fmr]$", re.I)

COP_SPOOL = 271  # the Crown Victoria cop: the bar and the badge are read from it
CHARGER_SPOOL = 269  # the Dodge Charger SRT8 cop: its push bar is the ram bar the Challenger and the Mustang get
RAMBAR_FILE = "ram_bar.json"
SIREN_LAMPS = (15, 16, 17, 18, 19, 20)  # its roof siren lamps (the lightbar's modules)
BADGE_BOX = (860, 748, 1024, 900)  # the badge in the shared livery texture (x0, y0, x1, y1)
STAR_SIZE = 0.55  # m, the star's width when the door's size is not known
STAR_SHARE_W, STAR_SHARE_H = (
    0.49,
    0.70,
)  # the vanilla badge's width and height as shares of the door's (measured on the Charger cop: the star is
#   about half the door's width and 70 % of its height); a door too small for that gets a smaller star, in the same proportions
STAR_SIZE_RANGE = (0.15, 0.80)  # m, the limits of the star's width
STAR_LOD_MAX = 3  # the CHP and FBI badges (police_agency) keep their many triangles on the finer LODs
STAR_MAX_TRIANGLES = {1: 1800, 2: 1100, 3: 800, 4: 260, 5: 60}  # per LOD, both doors
BELT_RISE = 0.12  # m: how far above its lowest point the window's lower edge is followed by the door's top
SURFACE_FACING = 0.2  # |normal.x| of the door surface's triangles the badge rides on: a character line's steep flanks count (below this a handle's edge)
STAR_LAYERS = {  # the badge's parts on each LOD: the navy star, its white outline, the lettering. The coarse LODs are what the Shift view and other
    1: (
        "navy",
        "ring",
        "letters",
    ),  # cars show (the full entry's masks 4, 8, 16 are LODs 3 or 4, 4 and 5), so they carry the star too, lighter
    2: ("navy", "ring", "letters"),
    3: ("navy", "ring", "letters"),
    4: ("navy", "ring"),
    5: ("navy",),
}
STAR_MAX_RAISE = 0.03  # m: the most a badge triangle that is still sunk after its splits is raised
STAR_LIFT = {
    1: (0.010, 0.014),
    2: (0.012, 0.017),
    3: (0.015, 0.020),
    4: (0.020, 0.026),
    5: (0.030, 0.036),
}  # m: the navy, then the white, off the LOD's own door surface
STAR_SPLIT = {
    1: (0.003, 3),
    2: (0.004, 2),
    3: (0.005, 1),
    4: (0.008, 1),
    5: (0.03, 0),
}  # per LOD: (tolerance in m, most splits): a badge triangle is
#   split in four while the door's surface at its edges' middles or its middle is further than the tolerance from the triangle's plane (a flat door keeps
#   the badge's own few triangles, a curved one gets more; the coarse LODs, whose door is a few flat triangles, next to none)
CACHE = REPO / "out" / "cache" / "police"


SIREN_TECHNIQUE = "dsf_siren"  # a lightbar lens: a Lights-atlas cell that glows with its lamp


def panel_name(rgb, technique=TECHNIQUE) -> str:
    return f"{technique}~{rgb[0]:02X}{rgb[1]:02X}{rgb[2]:02X}"


# --- the vanilla cop's pieces ------------------------------------------------------------


def vanilla_assets(archive=None) -> dict:
    """{"bar": [[(x, y, z) x3, (nx, ny, nz) x3, (r, g, b)]...], "star": RGBA image rows} from the game's
    Crown Victoria cop; read once, then from the cache."""
    path = CACHE / "assets.json"
    if path.exists():
        return json.loads(path.read_text())
    from dsfforza.game import car_render as cr
    from dsfforza.game import game_paths

    archive = game_paths.vanilla(archive, quiet=True)
    scene = cr.load_scene(archive, COP_SPOOL, interior=False, entry="full", physical=True)
    lamp = np.isin(scene.lamp, SIREN_LAMPS)
    lp = scene.pos[lamp].reshape(-1, 3)
    lo, hi = lp.min(0), lp.max(0)
    c = scene.pos.mean(1)
    painted = np.array([m.paint is not None for m in scene.materials])[scene.mat]
    sel = (
        (c[:, 0] > lo[0] - 0.08)
        & (c[:, 0] < hi[0] + 0.08)
        & (c[:, 2] > lo[2] - 0.12)
        & (c[:, 2] < hi[2] + 0.12)
        & (c[:, 1] > lo[1] - 0.06)
        & (c[:, 1] < hi[1] + 0.03)
        & ~painted
    )
    bar = []
    for t in np.flatnonzero(sel):
        material = scene.materials[scene.mat[t]]
        uv = scene.uv[t].mean(0)
        if material.texture is not None:
            tex = material.texture
            h, w = tex.shape[:2]
            rgb = tex[int((uv[1] % 1.0) * h) % h, int((uv[0] % 1.0) * w) % w, :3]
        else:
            rgb = material.colour
        rgb = [int(max(0.0, min(1.0, float(v))) * 255) for v in rgb[:3]]
        bar.append([scene.pos[t].tolist(), scene.nrm[t].tolist(), rgb])
    # the badge: the texture of the material that holds it (the 1024 x 1024 livery sheet)
    sheet = next(m.texture for m in scene.materials if m.texture is not None and m.texture.shape[:2] == (1024, 1024))
    x0, y0, x1, y1 = BADGE_BOX
    star = (np.clip(sheet[y0:y1, x0:x1], 0, 1) * 255).astype(int).tolist()
    CACHE.mkdir(parents=True, exist_ok=True)
    out = {"bar": bar, "star": star}
    path.write_text(json.dumps(out))
    return out


# --- the car's geometry --------------------------------------------------------------------


def _positions(section, sub) -> np.ndarray:
    pool = section.vertices_for(sub)
    used = sorted({i for t in sub.triangles() for i in t})
    return np.array([pool[i].position for i in used], dtype=np.float64) if used else np.zeros((0, 3))


def _open_window(door_poly) -> np.ndarray:
    """The window an open car's drawn door would have: the four corners of its top edge, from end to end, and the same a hand higher."""
    zs, top = [p[0] for p in door_poly], max(p[1] for p in door_poly)
    z0, z1 = min(zs), max(zs)
    return np.array([[0.0, top, z0], [0.0, top, z1], [0.0, top + 0.1, z1], [0.0, top + 0.1, z0]])


def car_frame(sections, door_poly=None):
    """The car's measurements from its glass (finest LOD): door box (z_front, z_rear, y_sill, y_belt) and roof
    (z of the windscreen top, z of the rear glass top, y of the roof, half width), or None without a windscreen.
    door_poly: the drawn door of a car with its top down (no side glass, the Z4 sDrive28i): its window stands on that door's top."""
    low = np.inf
    side = {"F": [], "M": [], "R": []}
    left_glass = []
    left_tris: dict = {}  # id(points) -> the piece's triangles (n, 3, 3): its outline is what the door's top follows
    ws = rg = border = None
    for s in sections:
        for sub in s.subsections:
            if sub.lod != 1:
                continue
            p = _positions(s, sub)
            if not len(p):
                continue
            low = min(low, float(p[:, 1].min()))
            if s.name.lower() == "body" and sub.material.lower().startswith("black_glass"):
                border = p
            if SIDE_GLASS.match(s.name):
                side[s.name[-1].upper()].append(p)
                if s.name[5].upper() == "L":
                    left_glass.append((s.name, p))
                    pool = s.vertices_for(sub)
                    left_tris[id(p)] = np.array(
                        [[pool[i].position for i in t] for t in sub.triangles()], dtype=np.float64
                    ).reshape(-1, 3, 3)
            elif s.name.lower() == "glassf":
                ws = p
            elif s.name.lower() == "glassr":
                rg = p
    if not left_glass and door_poly:
        g = _open_window(door_poly)
        left_glass.append(("glassLF", g))
        left_tris[id(g)] = g[[[0, 1, 2], [0, 2, 3]]]
    if (
        ws is None and border is not None and left_glass
    ):  # a windscreen that is no piece of its own (the Apollo): its printed border
        ahead = border[border[:, 2] < max(float(g[:, 2].mean()) for _name, g in left_glass)]
        ws = ahead if len(ahead) else None
    if (
        not left_glass or ws is None or not np.isfinite(low)
    ):  # (the One-77's windows are glassLM, the F50's glassLR: no F)
        return None
    # the side glass of one side, front to back: the first piece is the front door's window; a second one wide
    # enough is the rear door's (a quarter window behind it is not a door)
    pieces = sorted(
        [g for _name, g in left_glass if np.ptp(g[:, 2]) > 0.2] or [g for _name, g in left_glass],
        key=lambda g: g[:, 2].mean(),
    )
    front = pieces[0]
    rear_door = pieces[1] if len(pieces) > 1 and np.ptp(pieces[1][:, 2]) > 0.45 else None
    last = rear_door if rear_door is not None else front
    door = (
        float(front[:, 2].min()) - 0.06,
        float(last[:, 2].max()) + 0.08,
        low + SILL,
        float(front[:, 1].min()) - 0.02,
    )
    # one seed per door, at the middle of its window; the badge goes on the first (front) door's middle
    seeds = [float((front[:, 2].min() + front[:, 2].max()) / 2)]

    def low_span(
        g,
    ):  # the z span of a window's lowest 15 cm: where it sits on its door (the top of the window reaches ahead, up the pillar)
        low = g[g[:, 1] <= g[:, 1].min() + 0.15]
        return float(low[:, 2].min()), float(low[:, 2].max())

    spans = [low_span(front)]
    if rear_door is not None:
        seeds.append(float((rear_door[:, 2].min() + rear_door[:, 2].max()) / 2))
        spans.append(low_span(rear_door))
    z_ws = float(ws[ws[:, 1] >= ws[:, 1].max() - 0.02][:, 2].mean())
    z_rg = float(rg[rg[:, 1] >= rg[:, 1].max() - 0.02][:, 2].mean()) if rg is not None and len(rg) else z_ws + 1.2
    roof_y = max(float(ws[:, 1].max()), float(rg[:, 1].max()) if rg is not None and len(rg) else 0.0)
    half = float(np.abs(ws[:, 0]).max())
    # the windows' lower edge along the door: the door's top is the window's sill, which is not level (the glass of a coupe rises or falls
    # towards the rear), so the door's top is cut by it at each z and not by one height. The lowest of the triangles' edges at each z (a sill is one
    # long edge: its vertices are at its ends only), of the door's own window or windows (a quarter window behind the door sits higher)
    samples = []
    for g in [front] + ([rear_door] if rear_door is not None else []):
        for tri in left_tris.get(id(g), ()):
            for k in range(3):
                a, b = tri[k], tri[(k + 1) % 3]
                steps = max(2, int(np.linalg.norm(b - a) / 0.01))
                samples.append(a + (b - a) * np.linspace(0, 1, steps)[:, None])
    pts = np.concatenate(samples) if samples else front
    bins = np.arange(np.floor(pts[:, 2].min() / 0.02), np.ceil(pts[:, 2].max() / 0.02) + 1) * 0.02
    edge = [
        (float(z), float(pts[np.abs(pts[:, 2] - z) < 0.011][:, 1].min()))
        for z in bins
        if (np.abs(pts[:, 2] - z) < 0.011).any()
    ]
    ymin = min(e[1] for e in edge)
    edge = [
        e for e in edge if e[1] <= ymin + BELT_RISE
    ]  # (the sill, not the window's slanted ends up the pillars: beyond them the door's top stays level)
    belt = ([e[0] for e in edge], [e[1] - 0.02 for e in edge])
    return {
        "door": door,
        "door_seeds": seeds,
        "door_spans": spans,
        "z_ws": z_ws,
        "z_rg": z_rg,
        "roof_y": roof_y,
        "half": half,
        "belt": belt,
    }


def belt_y(frame, zs):
    """The door's top at each z of `zs`: the windows' lower edge less 2 cm (what the door box's y1 is at its lowest), by z; level beyond the glass."""
    zb, yb = frame["belt"]
    return np.interp(np.asarray(zs, dtype=float), zb, yb) + frame.get("belt_up", 0.0)


def _lerp_vertex(a, b, t):
    pos = tuple(a.position[k] + (b.position[k] - a.position[k]) * t for k in range(3))
    n = [a.normal[k] + (b.normal[k] - a.normal[k]) * t for k in range(3)]
    length = float(np.linalg.norm(n)) or 1.0
    uv0 = tuple(a.uv0[k] + (b.uv0[k] - a.uv0[k]) * t for k in range(2))
    uv1 = tuple(a.uv1[k] + (b.uv1[k] - a.uv1[k]) * t for k in range(2))
    return carbin.Vertex(pos, uv0, uv1, tuple(c / length for c in n), (a if t < 0.5 else b).extra)


def _split(poly, axis, bound, keep_high):
    """The polygon cut by the plane `axis` = bound: (the part on the kept side, the rest)."""
    inside, outside = [], []
    side = lambda v: (v.position[axis] - bound) * (1 if keep_high else -1) >= 0  # noqa: E731
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        sa, sb = side(a), side(b)
        (inside if sa else outside).append(a)
        if sa != sb:
            d = b.position[axis] - a.position[axis]
            cut = _lerp_vertex(a, b, (bound - a.position[axis]) / d if d else 0.5)
            inside.append(cut)
            outside.append(cut)
    return (inside if len(inside) >= 3 else []), (outside if len(outside) >= 3 else [])


def _split_edge(poly, p, q):
    """The polygon cut by the line p -> q in the (z, y) plane: (the part left of it, the rest)."""
    inside, outside = [], []
    dz, dy = q[0] - p[0], q[1] - p[1]
    side = lambda v: dz * (v.position[1] - p[1]) - dy * (v.position[2] - p[0])  # noqa: E731
    for i, a in enumerate(poly):
        b = poly[(i + 1) % len(poly)]
        sa, sb = side(a), side(b)
        (inside if sa >= 0 else outside).append(a)
        if (sa >= 0) != (sb >= 0):
            cut = _lerp_vertex(a, b, sa / (sa - sb))
            inside.append(cut)
            outside.append(cut)
    return (inside if len(inside) >= 3 else []), (outside if len(outside) >= 3 else [])


_NEAR_CACHE: dict = {}


def _near(regions, z0, z1, y0, y1):
    """The regions whose bounds touch the box, in order (a livery of thousands of brush regions would otherwise be walked for every triangle)."""
    if len(regions) < 24:
        return regions
    if _NEAR_CACHE.get("regions") is not regions or _NEAR_CACHE.get("n") != len(
        regions
    ):  # (the list itself is kept, so its id can't be reused by another)
        _NEAR_CACHE.update(
            regions=regions, n=len(regions), bounds=np.array([b for _, b in regions])
        )  # (n, 4): z0, z1, y0, y1
    b = _NEAR_CACHE["bounds"]
    hit = np.flatnonzero((b[:, 1] >= z0) & (b[:, 0] <= z1) & (b[:, 3] >= y0) & (b[:, 2] <= y1))
    return [regions[i] for i in hit]


def _carve(poly, regions):
    """(the parts of the polygon inside the union of convex `regions` (z, y points, counter-clockwise, with their
    bounds), the parts outside)."""

    def bounds(piece):
        zs, ys = [v.position[2] for v in piece], [v.position[1] for v in piece]
        return min(zs), max(zs), min(ys), max(ys)

    rest, inside = [(poly, bounds(poly))], []  # (the pieces not yet inside a region, their bounds)
    pz0, pz1, py0, py1 = rest[0][1]
    for region, (rz0, rz1, ry0, ry1) in _near(regions, pz0, pz1, py0, py1):
        left = []
        for piece, (pz0, pz1, py0, py1) in rest:
            if rz1 < pz0 or rz0 > pz1 or ry1 < py0 or ry0 > py1:  # (this piece is clear of the region: nothing to cut)
                left.append((piece, (pz0, pz1, py0, py1)))
                continue
            cur, outs = piece, []
            for i, a in enumerate(region):
                if not cur:
                    break
                cur, out = _split_edge(cur, a, region[(i + 1) % len(region)])
                if out:
                    outs.append(out)
            if cur:
                inside.append(cur)
            left.extend((o, bounds(o)) for o in outs)
        rest = left
    return inside, [piece for piece, _ in rest]


def _all_in(regions, poly):
    """Whether every corner of the polygon is in the union of the convex `regions` (see _carve)."""
    return all(_centroid_in(regions, [v]) for v in poly)


def _centroid_in(regions, poly):
    """Whether the polygon's centre is in the union of the convex `regions` (see _carve)."""
    z = sum(v.position[2] for v in poly) / len(poly)
    y = sum(v.position[1] for v in poly) / len(poly)
    for region, (rz0, rz1, ry0, ry1) in regions:
        if (
            rz0 <= z <= rz1
            and ry0 <= y <= ry1
            and all(
                (region[(i + 1) % len(region)][0] - a[0]) * (y - a[1])
                - (region[(i + 1) % len(region)][1] - a[1]) * (z - a[0])
                >= 0
                for i, a in enumerate(region)
            )
        ):
            return True
    return False


def _triangulate(pts):
    """A simple polygon [(z, y)...] as counter-clockwise triangles (ear clipping); [] if it has no area."""
    pts = [tuple(map(float, q)) for q in pts]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    n = len(pts)
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n))
    if n < 3 or abs(area) < 1e-9:
        return []
    idx = list(range(n)) if area > 0 else list(range(n - 1, -1, -1))
    cross = lambda a, b, c: (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])  # noqa: E731
    out = []
    while len(idx) > 3:
        for k in range(len(idx)):
            a, b, c = pts[idx[(k - 1) % len(idx)]], pts[idx[k]], pts[idx[(k + 1) % len(idx)]]
            if cross(a, b, c) <= 1e-12:
                continue
            inner = [pts[j] for j in idx if pts[j] not in (a, b, c)]
            if any(cross(a, b, q) >= 0 and cross(b, c, q) >= 0 and cross(c, a, q) >= 0 for q in inner):
                continue
            out.append((a, b, c))
            del idx[k]
            break
        else:
            del idx[0]  # no ear (a sliver or a crossing): drop a vertex and go on
    if len(idx) == 3 and cross(*(pts[j] for j in idx)) > 1e-12:
        out.append(tuple(pts[j] for j in idx))
    return out


def _regions(frame, shape):
    """A tweak shape (a box in metres or door fractions, or {"poly": [[z, y]...]}) as convex pieces with their bounds."""
    if "poly" in shape:
        pieces = _triangulate(shape["poly"])
    else:
        z0, z1, y0, y1 = _box_edges(frame, shape)
        pieces = [((z0, y0), (z1, y0), (z1, y1), (z0, y1))]
    return [
        (q, (min(c[0] for c in q), max(c[0] for c in q), min(c[1] for c in q), max(c[1] for c in q))) for q in pieces
    ]


def _flood(section, sub, ok, seeds):
    """The triangles of `sub` joined to a seed over triangles `ok` (an array over its triangles) across shared
    edges, the seeds being the triangles nearest to each (z, y, side) point. Triangles are joined where their
    corners coincide, so a seam that the mesh cuts (a door's shut line) stops the flood."""
    pool = section.vertices_for(sub)
    tris = sub.triangles()
    ids: dict = {}
    edges: dict = {}
    centres = np.zeros((len(tris), 3))
    for k, tri in enumerate(tris):
        corner = []
        for i in tri:
            q = pool[i].position
            corner.append(ids.setdefault((round(q[0], 3), round(q[1], 3), round(q[2], 3)), len(ids)))
        centres[k] = np.mean([pool[i].position for i in tri], axis=0)
        for e in ((corner[0], corner[1]), (corner[1], corner[2]), (corner[2], corner[0])):
            edges.setdefault((min(e), max(e)), []).append(k)
    near: dict = {}
    for ts in edges.values():
        for a in ts:
            near.setdefault(a, set()).update(b for b in ts if b != a)
    picked: set = set()
    for z, y, sign in seeds:
        d = (centres[:, 2] - z) ** 2 + (centres[:, 1] - y) ** 2 + 25.0 * ((centres[:, 0] * sign) < 0)
        d[~ok] = np.inf
        k = int(np.argmin(d))
        if not np.isfinite(d[k]) or d[k] > 0.3**2:
            continue
        stack = [k]
        picked.add(k)
        while stack:
            for u in near.get(stack.pop(), ()):
                if u not in picked and ok[u]:
                    picked.add(u)
                    stack.append(u)
    return picked, centres


CUT_GROWTH = 1.5  # the most pieces a coarse LOD's cut may make, as a share of its triangles (+ 40)
CUT_LOD_MIN = 4  # the LODs from this one are cut to a shape: their triangles are few and big, whole ones drew wedges across the door
FOLLOW_LODS = (
    2,
    3,
)  # the LODs that copy the finest LOD's white (see follow_finest); the door finder and the livery shapes work on the others
FOLLOW_RES = 0.001  # m: the sampling grid of that copy
NO_WHITE = ("mirror", "wing", "spoiler", "trunk", "hood", "bumper")  # sections the white never goes on


def keep_black(sections, boxes):
    """The sections with the body paint that stands out of the doors in `boxes` ("black" in the car's livery entry: a mirror's foot, one mesh
    with the door) as police black, so the door's white leaves it: [{"zm", "ym", "x": [at ym[0], at ym[1]]}], the triangles whose middle is in the
    box and further out than the line between the two x."""
    if not boxes:
        return sections
    out = []
    for section in sections:
        subs, extra = [], []
        for sub in section.subsections:
            if section.name.lower() == "body" and fm.resolve(section, sub).role == fm.PAINT and len(sub.indices):
                pool = section.vertices_for(sub)
                keep, take = [], []
                for tri in sub.triangles():
                    x, y, z = np.mean([pool[i].position for i in tri], axis=0)
                    foot = any(
                        b["zm"][0] <= z <= b["zm"][1]
                        and b["ym"][0] <= y <= b["ym"][1]
                        and abs(x) > np.interp(y, b["ym"], b["x"])
                        for b in boxes
                    )
                    (take if foot else keep).extend(tri)
                if take:
                    extra.append(dataclasses.replace(sub, material=BLACK_TRIM, index_type=4, indices=take))
                    sub = dataclasses.replace(sub, index_type=4, indices=keep)
            subs.append(sub)
        out.append(dataclasses.replace(section, subsections=[*subs, *extra]) if extra else section)
    return out


def black_parts(sections, parts):
    """The sections with the trims in `parts` ("black_parts" in the car's livery entry: [[section, material]]) as police black: the DeLorean's
    grey plastic nose and tail."""
    if not parts:
        return sections
    wanted = {(name.lower(), material) for name, material in parts}
    return [
        dataclasses.replace(
            s,
            subsections=[
                dataclasses.replace(sub, material=BLACK_TRIM) if (s.name.lower(), sub.material) in wanted else sub
                for sub in s.subsections
            ],
        )
        for s in sections
    ]


def drop_pieces(sections, boxes):
    """The sections without the pictures stuck on the car's sides that a police car does not have ("drop" in the car's livery entry: the
    Carrera RS's script, the Cayman R's PORSCHE band): [{"material", "zm", "ym"}], the triangles of that material whose middle is in the box."""
    for box in boxes:
        (z0, z1), (y0, y1) = box["zm"], box["ym"]
        out = []
        for section in sections:
            subs = []
            for sub in section.subsections:
                if sub.material == box["material"] and len(sub.indices):
                    pool = section.vertices_for(sub)
                    keep = []
                    for tri in sub.triangles():
                        _x, y, z = np.mean([pool[i].position for i in tri], axis=0)
                        if not (z0 <= z <= z1 and y0 <= y <= y1):
                            keep.extend(tri)
                    sub = dataclasses.replace(sub, index_type=4, indices=keep)
                subs.append(sub)
            out.append(dataclasses.replace(section, subsections=subs))
        sections = out
    return sections


BLACK_TRIM = "dsf_panel~0E0E10"  # a flat dark cell: the police black


def black_trim(sections, material: str, y_min: float):
    """The triangles of the body's `material` trim whose middle is above y_min (a roof rail: the Q7's are chrome-grey `misc`; the mirrors keep theirs)
    as the police black, on every LOD; returns (sections, triangles changed)."""
    out, changed = [], 0
    for section in sections:
        pool_of = section.vertices_for
        subs, extra = [], []
        for sub in section.subsections:
            if section.name.lower() != "body" or sub.material != material or not sub.triangles():
                subs.append(sub)
                continue
            pool = pool_of(sub)
            keep, take = [], []
            for tri in sub.triangles():
                (take if sum(pool[i].position[1] for i in tri) / 3 >= y_min else keep).append(tri)
            if take:
                changed += len(take)
                subs.append(dataclasses.replace(sub, index_type=4, indices=[i for t in keep for i in t]))
                extra.append(
                    dataclasses.replace(sub, material=BLACK_TRIM, index_type=4, indices=[i for t in take for i in t])
                )
            else:
                subs.append(sub)
        out.append(dataclasses.replace(section, subsections=[*subs, *extra]) if extra else section)
    return out, changed


MASK_MIN_REGIONS = 24  # a shape of more convex pieces than this (a brush livery's outline) is rasterised, to tell the triangles wholly in or out of it
MASK_RES = (
    0.000625  # m per pixel of that picture: one brush cell (CELL), so no stroke of the livery is narrower than a pixel
)
MASK_WITH_PLANES = True  # the picture-based cut is used on the pieces a plane cut (the roof's) leaves too
MASK_CARVE_REGIONS = 10  # a triangle on the edge that few regions reach is cut to them at once (a straight stretch of the outline: one cut), not halved
MASK_MIN_EDGE = 0.004  # m: a triangle on the shape's edge is halved (longest edge first) until its edges are this short, then cut exactly


class _Mask:
    """The union of convex regions (z, y points) as a picture: `cover(poly)` is 1 when a polygon (vertices with .position) lies wholly in the
    union, 0 when wholly outside it, None when it crosses its edge. Cutting a triangle that is clear of the shape's edge into one piece per region
    it overlaps (the regions are the shape's outline triangulated) was a car triangle in hundreds of pieces (a brush livery: 500,000 triangles)."""

    def __init__(self, regions):
        from PIL import Image, ImageDraw

        self.z0 = min(b[0] for _, b in regions) - MASK_RES
        self.y1 = max(b[3] for _, b in regions) + MASK_RES
        z1, y0 = max(b[1] for _, b in regions) + MASK_RES, min(b[2] for _, b in regions) - MASK_RES
        self.w, self.h = int((z1 - self.z0) / MASK_RES) + 2, int((self.y1 - y0) / MASK_RES) + 2
        image = Image.new("L", (self.w, self.h), 0)
        draw = ImageDraw.Draw(image)
        for region, _ in regions:
            draw.polygon([((z - self.z0) / MASK_RES, (self.y1 - y) / MASK_RES) for z, y in region], fill=1)
        self.mask = np.asarray(image, bool)

    def pixels(self, poly):
        return [((v.position[2] - self.z0) / MASK_RES, (self.y1 - v.position[1]) / MASK_RES) for v in poly]

    def crop(self, x0, y0, x1, y1):
        """The picture's pixels x0..x1, y0..y1 (empty outside it)."""
        out = np.zeros((y1 - y0, x1 - x0), bool)
        cx0, cy0 = max(x0, 0), max(y0, 0)
        part = self.mask[cy0 : min(y1, self.h), cx0 : min(x1, self.w)]
        if part.size:
            out[cy0 - y0 : cy0 - y0 + part.shape[0], cx0 - x0 : cx0 - x0 + part.shape[1]] = part
        return out

    def share(self, poly, n: int = 6) -> float:
        """The share of the polygon's corners, middle and a lattice of points (n a side) that fall in the union: for a triangle with no area in
        the side view, which the picture cannot cut (its pixels are a line)."""
        pts = np.array(self.pixels(poly), float)
        got = []
        for i in range(n + 1):
            for j in range(n + 1 - i):
                w = np.array([i, j, n - i - j], float) / n
                x, y = (w[:, None] * pts[:3]).sum(0)
                ix, iy = int(x), int(y)
                got.append(0 <= ix < self.w and 0 <= iy < self.h and bool(self.mask[iy, ix]))
        return sum(got) / len(got)

    def cover(self, poly):
        from PIL import Image, ImageDraw

        pts = self.pixels(poly)
        x0, x1 = int(min(p[0] for p in pts)) - 1, int(max(p[0] for p in pts)) + 2
        y0, y1 = int(min(p[1] for p in pts)) - 1, int(max(p[1] for p in pts)) + 2
        if x1 < 0 or y1 < 0 or x0 > self.w or y0 > self.h:
            return 0
        tri = Image.new("L", (x1 - x0, y1 - y0), 0)
        ImageDraw.Draw(tri).polygon([(x - x0, y - y0) for x, y in pts], fill=1)
        t = np.asarray(tri, bool)
        crop = self.crop(x0, y0, x1, y1)
        n = int(t.sum())
        if n < 4:  # (a speck of a triangle: its centre says)
            return 1 if _centroid_hit(crop, t) else 0
        inside = int((t & crop).sum())
        return 1 if inside == n else 0 if inside == 0 else None


def _centroid_hit(crop, t) -> bool:
    ys, xs = np.nonzero(t)
    return bool(len(xs)) and bool(crop[int(ys.mean()), int(xs.mean())])


def _vertex_at(tri, z, y):
    """A vertex of the triangle `tri` (3 vertices) at (z, y) in its plane's projection: every attribute by barycentric weights."""
    (a, b, c) = tri
    az, ay, bz, by, cz, cy = a.position[2], a.position[1], b.position[2], b.position[1], c.position[2], c.position[1]
    det = (by - cy) * (az - cz) + (cz - bz) * (ay - cy)
    if abs(det) < 1e-14:
        return a
    wa = ((by - cy) * (z - cz) + (cz - bz) * (y - cy)) / det
    wb = ((cy - ay) * (z - cz) + (az - cz) * (y - cy)) / det
    wc = 1 - wa - wb
    mix = lambda f: tuple(wa * f(a)[k] + wb * f(b)[k] + wc * f(c)[k] for k in range(len(f(a))))  # noqa: E731
    pos = mix(lambda v: v.position)
    n = mix(lambda v: v.normal)
    length = math.sqrt(sum(q * q for q in n)) or 1.0
    return carbin.Vertex(
        pos,
        mix(lambda v: v.uv0),
        mix(lambda v: v.uv1),
        tuple(q / length for q in n),
        max(((wa, a), (wb, b), (wc, c)), key=lambda t: t[0])[1].extra,
    )


def _raster_cut(poly, within, exclude, in_mask, out_mask, whites, rest):
    """A triangle the livery's edge crosses in many places, split into the white and the rest as polygons: the white (in the shape, not cut out)
    and the remainder are each outlined from the pictures and triangulated once, then cut to the triangle's own edges. A big flat panel triangle
    gave a piece for every few millimetres of the livery's outline (about 17,000 of them), these give one for each corner of it."""
    from PIL import Image, ImageDraw, ImageFilter

    from dsfforza.convert import cutout

    ref = in_mask if in_mask is not None else out_mask
    pts = ref.pixels(poly)
    x0, x1 = int(min(p[0] for p in pts)) - 2, int(max(p[0] for p in pts)) + 3
    y0, y1 = int(min(p[1] for p in pts)) - 2, int(max(p[1] for p in pts)) + 3
    tri = Image.new("L", (x1 - x0, y1 - y0), 0)
    ImageDraw.Draw(tri).polygon([(x - x0, y - y0) for x, y in pts], fill=255)
    span = np.asarray(tri.filter(ImageFilter.MaxFilter(3))) > 0
    want = in_mask.crop(x0, y0, x1, y1) if in_mask is not None else np.ones_like(span)
    gone = out_mask.crop(x0, y0, x1, y1) if out_mask is not None else np.zeros_like(span)
    white = span & want & ~gone
    other = span & ~white
    # the triangle's edges, counter-clockwise in (z, y)
    corners = [(v.position[2], v.position[1]) for v in poly]
    area = sum(corners[i][0] * corners[(i + 1) % 3][1] - corners[(i + 1) % 3][0] * corners[i][1] for i in range(3))
    edges = [(corners[i], corners[(i + 1) % 3]) if area > 0 else (corners[(i + 1) % 3], corners[i]) for i in range(3)]
    for part, out in ((white, whites), (other, rest)):
        if not part.any():
            continue
        triangles, _ = cutout._fork_mask_triangles(part.tolist(), 0.0, 0.0, 0.7)
        for t in triangles:
            piece = [_vertex_at(poly, ref.z0 + (x0 + x) * MASK_RES, ref.y1 - (y0 + y) * MASK_RES) for x, y in t]
            for p, q in edges:
                if not piece:
                    break
                piece, _outside = _split_edge(piece, p, q)
            if piece:
                out.append(piece)


def _adaptive(poly, within, exclude, in_mask, out_mask, whites, rest):
    """The polygon (3 vertices) split into `whites` (inside the shape `within`, not in `exclude`) and `rest`: where the pictures say it is wholly
    one or the other it is kept whole; on the shape's edge it is halved on its longest edge until it is MASK_MIN_EDGE across, and only then cut
    to the regions (a few of them reach a triangle that small; a big triangle was cut to hundreds, one piece each)."""
    zs, ys = [v.position[2] for v in poly], [v.position[1] for v in poly]
    # a ledge seen edge-on from the side (a sliver in the (z, y) the livery is drawn in) has no area for a picture to say anything about: cut exactly
    edge2 = (
        max((zs[i] - zs[(i + 1) % 3]) ** 2 + (ys[i] - ys[(i + 1) % 3]) ** 2 for i in range(3))
        if len(poly) == 3
        else 0.0
    )
    sliver = (
        len(poly) == 3 and abs((zs[1] - zs[0]) * (ys[2] - ys[0]) - (zs[2] - zs[0]) * (ys[1] - ys[0])) < 2e-3 * edge2
    )
    if sliver and (in_mask is not None or within is None) and (out_mask is not None or not exclude):
        # no area to cut in the side view: the whole triangle goes with the larger share of it that is in the shape and not cut out
        white = (in_mask.share(poly) if in_mask is not None else 1.0) * (
            1.0 - (out_mask.share(poly) if out_mask is not None else 0.0)
        )
        (whites if white >= 0.5 else rest).append(poly)
        return
    inside = None if sliver else in_mask.cover(poly) if in_mask is not None else (1 if within is None else None)
    cut_out = None if sliver else out_mask.cover(poly) if out_mask is not None else (0 if not exclude else None)
    if inside == 0 or cut_out == 1:
        rest.append(poly)
        return
    if inside == 1 and cut_out == 0:
        whites.append(poly)
        return
    reach = sum(len(_near(r, min(zs), max(zs), min(ys), max(ys))) for r in (within, exclude) if r)
    if reach > MASK_CARVE_REGIONS and len(poly) == 3 and not sliver and (in_mask is not None or out_mask is not None):
        _raster_cut(poly, within, exclude, in_mask, out_mask, whites, rest)
        return
    pieces = [poly]
    if within is not None:
        kept = []
        for piece in pieces:
            ins, outs = _carve(piece, within)
            kept.extend(ins)
            rest.extend(outs)
        pieces = kept
    if exclude:
        kept = []
        for piece in pieces:
            ins, outs = _carve(piece, exclude)
            rest.extend(ins)
            kept.extend(outs)
        pieces = kept
    whites.extend(pieces)


def _wound_like(work, base, ref, j):
    """The triangle (base[0], base[j], base[j + 1]) of a cut piece, its corners swapped where its facing is the reverse of the source triangle `ref`'s
    (the cut keeps no handedness: on the car's other side the pieces came out turned round, and a game culls a back face: a hole in the door)."""
    a, b, c = (np.asarray(work[i].position, float) for i in (base[0], base[j], base[j + 1]))
    r0, r1, r2 = (np.asarray(v.position, float) for v in ref)
    if np.cross(b - a, c - a) @ np.cross(r1 - r0, r2 - r0) < 0:
        return (base[0], base[j + 1], base[j])
    return (base[0], base[j], base[j + 1])


def whiten(
    sections,
    pick,
    rgb=WHITE,
    exclude=(),
    within=None,
    technique="dsf_paintpanel",
    lods=None,
    kinds=("textured",),
    skip=None,
    materials=None,
):
    """`sections` with the body-paint triangles that `pick(section, sub, pool, triangles)` selects moved to a flat
    `rgb` subsection: it returns (triangle indices, planes to cut them to or ()), or None to leave the
    subsection. Cut pieces keep the paint's vertices where whole. `within` (convex regions, see _regions): the white is
    cut to them; `exclude`: regions it is cut out of (what is inside stays paint); `lods`: only those LODs; `kinds`: the paint materials taken (a coarse LOD may tile it); `materials`: these trim materials instead of the paint (a car whose livery shape covers its black door strips). Returns (sections, triangles moved)."""
    name = (
        technique if technique == "dsf_paintpanel" else panel_name(rgb, technique)
    )  # paint-material grey (forza2dsf.PANEL_UV)
    skip = NO_WHITE if skip is None else skip  # (sections that keep their paint: the default is the police car's)
    moved = 0
    out = []
    big = (within is not None and len(within) > MASK_MIN_REGIONS) or (exclude and len(exclude) > MASK_MIN_REGIONS)
    in_mask = (
        _Mask(within) if big and within else None
    )  # (both pictures when either shape is a brush livery's: the cut works from them)
    out_mask = _Mask(exclude) if big and exclude else None
    for section in sections:
        if section.name.lower().startswith(
            skip
        ):  # the mirrors, the spoiler (a wing is body-coloured paint too), the lids and the bumpers keep their paint
            out.append(section)
            continue
        pools = {False: list(section.lod_vertices), True: list(section.lod0_vertices)}
        subs, extra = [], []
        for sub in section.subsections:
            m = fm.resolve(section, sub)
            if (
                (m.role != fm.PAINT if materials is None else sub.material not in materials)
                or m.family != fm.NODAMAGE
                or m.kind not in kinds
                or (lods is not None and sub.lod not in lods)
            ):
                subs.append(sub)
                continue
            pool = pools[sub.lod == 0]
            tris = sub.triangles()
            chosen = pick(section, sub, pool, tris)
            if not chosen or not chosen[0]:
                subs.append(sub)
                continue
            picked, planes = chosen
            # the LODs between the finest and CUT_LOD_MIN take whole triangles (cutting them would grow the car past its size limits); the coarsest
            # are cut to the shape, unless that breaks their triangles into more than CUT_GROWTH times as many (a shape of many convex pieces)
            attempts = (True,) if 1 < sub.lod < CUT_LOD_MIN else ((False, True) if sub.lod >= CUT_LOD_MIN else (False,))
            for whole in attempts:
                work = list(pool)  # (this attempt's vertices: kept only when it is the one taken)
                keep, take = [], []
                for k, tri in enumerate(tris):
                    if k not in picked:
                        keep.append(tri)
                        continue
                    poly, rest = [work[i] for i in tri], []
                    if not whole and not planes and (in_mask is not None or out_mask is not None):
                        # a brush livery's outline: only the triangles on its edge are cut, and those finely (_adaptive)
                        whites, rest = [], []
                        _adaptive(poly, within, exclude, in_mask, out_mask, whites, rest)
                        if len(whites) == 1 and whites[0] is poly and not rest:
                            take.append(tri)
                            continue
                        if len(rest) == 1 and rest[0] is poly and not whites:
                            keep.append(tri)
                            continue
                        for piece, target in [(p, keep) for p in rest] + [(p, take) for p in whites]:
                            base = []
                            for v in piece:
                                work.append(v)
                                base.append(len(work) - 1)
                            for j in range(1, len(base) - 1):
                                target.append(_wound_like(work, base, [pool[i] for i in tri], j))
                        continue
                    if whole and not planes and (within is not None or exclude):
                        inside = (within is None or _centroid_in(within, poly)) and not (
                            exclude and _centroid_in(exclude, poly)
                        )
                        (take if inside else keep).append(tri)
                        continue
                    if (
                        not whole
                        and sub.lod >= CUT_LOD_MIN
                        and not planes
                        and not exclude
                        and within is not None
                        and _all_in(within, poly)
                    ):
                        take.append(tri)  # (wholly inside the shape: no cut)
                        continue
                    for axis, bound, high in planes:
                        if not poly:
                            break
                        poly, outside = _split(poly, axis, bound, high)
                        if outside:
                            rest.append(outside)
                    whites = [poly] if poly else []
                    if MASK_WITH_PLANES and planes and (in_mask is not None or out_mask is not None):
                        # cut to the planes (the roof's: a piece may have more than 3 corners), then to a brush livery's outline as above
                        cut = []
                        for piece in whites:
                            for j in range(1, len(piece) - 1):
                                _adaptive(
                                    [piece[0], piece[j], piece[j + 1]], within, exclude, in_mask, out_mask, cut, rest
                                )
                        whites = cut
                    elif within is not None:
                        inside = []
                        for piece in whites:
                            ins, outs = _carve(piece, within)
                            inside.extend(ins)
                            rest.extend(outs)
                        whites = inside
                    if exclude and not (
                        MASK_WITH_PLANES and planes and (in_mask is not None or out_mask is not None)
                    ):  # the regions are cut out of the white: what falls inside them is paint again
                        kept = []
                        for piece in whites:
                            ins, outs = _carve(piece, exclude)
                            rest.extend(ins)
                            kept.extend(outs)
                        whites = kept
                    if not planes and not exclude and within is None:
                        take.append(tri)
                        continue
                    for piece, target in [(p, keep) for p in rest] + [(p, take) for p in whites]:
                        base = []
                        for v in piece:
                            work.append(v)
                            base.append(len(work) - 1)
                        for j in range(1, len(base) - 1):
                            target.append(_wound_like(work, base, [pool[i] for i in tri], j))
                if (
                    whole or sub.lod < CUT_LOD_MIN or len(keep) + len(take) <= CUT_GROWTH * len(tris) + 40
                ):  # (else too many pieces: this LOD takes whole triangles)
                    pool[:] = work
                    break
            if take:
                moved += len(take)
                subs.append(dataclasses.replace(sub, index_type=4, indices=[i for t in keep for i in t]))
                extra.append(
                    carbin.SubSection(
                        name, sub.lod, 4, (0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0), [i for t in take for i in t]
                    )
                )
            else:
                subs.append(sub)
        out.append(
            dataclasses.replace(
                section, lod_vertices=pools[False], lod0_vertices=pools[True], subsections=[*subs, *extra]
            )
            if extra
            else section
        )
    return out, moved


def _normals(pool, tris):
    n = np.array([np.mean([pool[i].normal for i in tri], axis=0) for tri in tris]).reshape(-1, 3)
    return n


_DEBUG = False
DOOR_WALLED = 0.75  # share of an island's border that must touch the shut line for it to be a door
DOOR_MAX_LENGTH = 1.7  # m: a door outline longer or taller than this was a leak, not a door
DOOR_MAX_HEIGHT = 0.95
GROOVE = 0.012  # m: a triangle narrower than this (its smallest height) is part of a shut line or crease, not a panel


def _triangle_data(pool, tris):
    """(positions (T, 3, 3), centres (T, 3), smallest height (T,), neighbours {k: set}) of a subsection's triangles;
    neighbours are triangles sharing an edge (corners welded by position)."""
    pos = np.array([[pool[i].position for i in tri] for tri in tris], dtype=np.float64).reshape(-1, 3, 3)
    centres = pos.mean(1)
    area = np.linalg.norm(np.cross(pos[:, 1] - pos[:, 0], pos[:, 2] - pos[:, 0]), axis=1) / 2
    longest = np.max([np.linalg.norm(pos[:, i] - pos[:, (i + 1) % 3], axis=1) for i in range(3)], axis=0)
    height = np.divide(2 * area, longest, out=np.zeros_like(area), where=longest > 0)
    ids: dict = {}
    edges: dict = {}
    for k, tri in enumerate(tris):
        corner = [ids.setdefault(tuple(np.round(pool[i].position, 3)), len(ids)) for i in tri]
        for e in ((corner[0], corner[1]), (corner[1], corner[2]), (corner[2], corner[0])):
            edges.setdefault((min(e), max(e)), []).append(k)
    near: dict = {}
    for ts in edges.values():
        for a in ts:
            near.setdefault(a, set()).update(b for b in ts if b != a)
    return pos, centres, height, near


def _hull(points):
    """The convex hull of 2-D points (monotone chain), counter-clockwise, as an array."""
    pts = sorted({(round(float(a), 5), round(float(b), 5)) for a, b in points})
    if len(pts) < 3:
        return np.array(pts)

    def half(seq):
        out = []
        for q in seq:
            while (
                len(out) >= 2
                and (out[-1][0] - out[-2][0]) * (q[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (q[0] - out[-2][0])
                <= 0
            ):
                out.pop()
            out.append(q)
        return out[:-1]

    return np.array(half(pts) + half(pts[::-1]))


def _in_hull(hull, zs, ys):
    """Which of the points (zs[i], ys[i]) are inside the convex polygon `hull` (counter-clockwise)."""
    zs, ys = np.asarray(zs, float), np.asarray(ys, float)
    inside = np.ones(len(zs), bool)
    for i in range(len(hull)):
        a, b = hull[i], hull[(i + 1) % len(hull)]
        inside &= (b[0] - a[0]) * (ys - a[1]) - (b[1] - a[1]) * (zs - a[0]) >= -1e-9
    return inside


def door_island(frame, seed_z, sign, data, tris, normals):
    """One door by its own outline: the door is modelled with a shut line round it, a closed strip of sliver
    triangles. Flood from the door's middle over the panel triangles (not slivers) up to that line, close the
    door upward to the belt line (a crease across the door is a sliver strip too, and cut the top off), and fill
    what the flood left inside (the handle). Returns the triangle set, or None where the mesh has no such line
    (a coarse LOD: the flood runs past the door box or finds next to nothing)."""
    _z0, _z1, y0, y1 = frame["door"]
    pos, centres, height, near = data
    on_side = centres[:, 0] * sign > 0.4
    belt = belt_y(frame, centres[:, 2])  # the door's top at each triangle's z
    ok = (
        (height >= GROOVE) & on_side & (centres[:, 1] <= belt)
    )  # (the flood stays under the sill: over the end of the shut line it would run on behind the door)
    # the door lies beside its window: seeds across the window's span, at three heights; the island that spans most of
    # the window (a fender or a skirt next to the seed point is not the door) and, of those, the biggest
    span = next(
        (s for z, s in zip(frame["door_seeds"], frame.get("door_spans", [])) if z == seed_z),
        (seed_z - 0.2, seed_z + 0.2),
    )
    tried = set()
    cands = []
    for zz in np.linspace(span[0], span[1], 5):
        for yy in ((y0 + y1) / 2, (y0 + y1) / 2 - 0.12, (y0 + y1) / 2 + 0.08):
            d = (centres[:, 2] - zz) ** 2 + (centres[:, 1] - yy) ** 2
            d[~ok] = np.inf
            k = int(np.argmin(d))
            if not np.isfinite(d[k]) or d[k] > 0.3**2 or k in tried:
                continue
            tried.add(k)
            cand = {k}
            stack = [k]
            while stack:
                for u in near.get(stack.pop(), ()):
                    if u not in cand and ok[u]:
                        cand.add(u)
                        stack.append(u)
            if not any(cand <= other for other in cands):
                cands.append(cand)
    # a crease across the door splits it in two floods: islands over the same stretch of z are one column
    columns: list = []
    for cand in cands:
        cz = centres[sorted(cand)][:, 2]
        for col in columns:
            lo, hi = np.min(centres[sorted(col)][:, 2]), np.max(centres[sorted(col)][:, 2])
            if min(hi, cz.max()) - max(lo, cz.min()) > 0.5 * min(hi - lo, np.ptp(cz)):
                col |= cand
                break
        else:
            columns.append(set(cand))
    best, best_key = None, None
    for col in columns:
        cc = centres[sorted(col)]
        gap = max(
            span[0] - cc[:, 2].max(), cc[:, 2].min() - span[1], 0.0
        )  # how far the column lies from the window's span
        if (
            gap > 0.4
            or len(col) < 12
            or np.ptp(cc[:, 2]) > DOOR_MAX_LENGTH
            or np.ptp(cc[:, 2]) < 0.35
            or np.ptp(cc[:, 1]) < 0.3
        ):
            continue
        # the door runs from its sill up to the window's sill (a fender or a skirt does not)
        reaches = bool(cc[:, 1].max() >= y1 - 0.15 and cc[:, 1].min() <= y0 + 0.12)
        # a door is walled in by its shut line: most of its border touches slivers; a fender's is open mesh (the arch)
        good = sum(1 for k in col for u in near.get(k, ()) if u not in col and height[u] < GROOVE)
        opened = sum(max(0, 3 - len(near.get(k, ()))) for k in col)
        walled = good / max(1, good + opened)
        if walled < DOOR_WALLED:
            continue  # the shut line does not close round it: this mesh has no door outline here
        key = (round(walled, 1), reaches, -round(gap, 2), len(col))
        if _DEBUG:
            print(
                "  column",
                len(col),
                f"z[{cc[:, 2].min():.2f},{cc[:, 2].max():.2f}] y[{cc[:, 1].min():.2f},{cc[:, 1].max():.2f}]",
                f"gap {gap:.2f} reaches {reaches} walled {walled:.2f}",
            )
        if best_key is None or key > best_key:
            best, best_key = col, key
    if best is None:
        return None
    island = best
    idx = np.fromiter(island, dtype=int)
    if len(idx) < 12:
        return None
    c = centres[idx]
    if np.ptp(c[:, 2]) > DOOR_MAX_LENGTH or np.ptp(c[:, 1]) > DOOR_MAX_HEIGHT or c[:, 1].min() < y0 - 0.2:
        return None  # the flood ran out of the door (a car with no shut line there): no door by its outline
    # the door's top: above the flood's highest triangles, between the z-extent of its top rows and up to the belt
    top = c[:, 1].max()
    rows = c[c[:, 1] >= top - 0.06]
    zl, zr = rows[:, 2].min(), rows[:, 2].max()
    skin = float(np.median(np.abs(rows[:, 0])))
    for q in range(len(tris)):
        if (
            q not in island
            and on_side[q]
            and top - 0.06 <= centres[q, 1] <= belt[q] + 0.03
            and zl - 0.02 <= centres[q, 2] <= zr + 0.02
            and abs(abs(centres[q, 0]) - skin) <= 0.07
            and abs(normals[q, 0]) >= 0.2
        ):
            island.add(q)
    # what the shut line's loop encloses and the flood did not reach (the handle recess and the panel round it): the
    # door is a convex shape, so the triangles of its skin inside the hull of what was found belong to it
    idx = np.fromiter(island, dtype=int)
    # (the hull takes in the slivers that touch the flood too: the notch round a handle ends on the shut line)
    edge = {u for q in island for u in near.get(q, ()) if height[u] < GROOVE}
    idx = np.fromiter(island | edge, dtype=int)
    hull = _hull(pos[idx].reshape(-1, 3)[:, [2, 1]])
    if len(hull) >= 3:
        inside = _in_hull(hull, centres[:, 2], centres[:, 1])
        for q in np.flatnonzero(inside & on_side):
            if q not in island and centres[q, 1] <= belt[q] + 0.03 and abs(abs(centres[q, 0]) - skin) <= 0.15:
                island.add(int(q))
    return island


def _outline(pos, island):
    """The boundary of a set of triangles, as segments (z1, y1, z2, y2): the edges only one of them has (corners
    welded by position)."""
    count: dict = {}
    for k in island:
        keys = [tuple(np.round(pos[k][i], 3)) for i in range(3)]
        for a, b in ((0, 1), (1, 2), (2, 0)):
            e = (keys[a], keys[b]) if keys[a] <= keys[b] else (keys[b], keys[a])
            count[e] = count.get(e, 0) + 1
    return [(a[2], a[1], b[2], b[1]) for (a, b), n in count.items() if n == 1]


def _inside(segments, zs, ys):
    """Even-odd test of the points (zs[i], ys[i]) against a set of closed outlines given as segments."""
    zs, ys = np.asarray(zs, float), np.asarray(ys, float)
    inside = np.zeros(len(zs), bool)
    for z1, y1, z2, y2 in segments:
        if y1 == y2:
            continue
        cross = ((y1 > ys) != (y2 > ys)) & (zs < (z2 - z1) * (ys - y1) / (y2 - y1) + z1)
        inside ^= cross
    return inside


def door_lods(sections, frame, seed_zs):
    """(the LODs whose body paint has a door outline (door_island finds it), {side: the outline's segments} at the
    finest of them): the doors are taken by the outline there, and by that outline's shape in the other LODs."""
    found = set()
    outlines: dict = {}
    pieces: dict = {}  # lod -> the centres of the first door's triangles (its subsections' islands together)
    for section in sorted(sections, key=lambda s: s.name):
        if section.name.lower() != "body":
            continue  # the door is a panel of the body; a skirt beside it has a shut line of its own
        for sub in sorted(section.subsections, key=lambda u: u.lod):
            m = fm.resolve(section, sub)
            if m.role != fm.PAINT or m.family != fm.NODAMAGE or m.kind != "textured":
                continue
            pool = section.vertices_for(sub)
            tris = sub.triangles()
            if not tris:
                continue
            data = _triangle_data(pool, tris)
            n = _normals(pool, tris)
            islands = {s: [door_island(frame, z, s, data, tris, n) for z in seed_zs] for s in (1, -1)}
            if any(i for v in islands.values() for i in v):
                found.add(sub.lod)
                if islands[1][0]:
                    pieces.setdefault(sub.lod, []).append(data[1][sorted(islands[1][0])])
                if sub.lod == min(found):  # the finest LOD with outlines: its shape is what the coarser ones follow
                    for s, v in islands.items():
                        outlines[s] = [seg for i in v if i for seg in _outline(data[0], i)] + (
                            outlines.get(s, []) if outlines.get("lod") == sub.lod else []
                        )
                    outlines["lod"] = sub.lod
    outlines.pop("lod", None)
    for sign in (1, -1):  # the same, for the coarser LODs
        if not outlines.get(sign) and outlines.get(-sign):
            outlines[sign] = list(outlines[-sign])
    centre = None
    if found and min(found) in pieces:
        c = np.vstack(pieces[min(found)])
        # the door's middle and its size (the triangles' centres fall a little short of its edges)
        centre = (
            float((c[:, 2].min() + c[:, 2].max()) / 2),
            float((c[:, 1].min() + c[:, 1].max()) / 2),
            1.1 * float(c[:, 2].max() - c[:, 2].min()),
            1.1 * float(c[:, 1].max() - c[:, 1].min()),
        )
    return found, outlines, centre


SKIN_DEPTH = 0.035  # m: a picked triangle this far inside another picked one over it (in the side view) is the door's inner shell, not its skin


def _skin_only(pool, tris, chosen):
    """`chosen` (triangle indices of `tris`) without what lies more than SKIN_DEPTH behind another chosen triangle at its (z, y), by side:
    a door modelled as a closed shell has its inner face joined to its skin, and seen through the window it came out white (the Ferrari 360)."""
    if len(chosen) < 2:
        return chosen
    idx = np.array(sorted(chosen))
    pos = np.array([[pool[i].position for i in tris[k]] for k in idx], dtype=np.float64).reshape(-1, 3, 3)
    centre = pos.mean(1)
    keep = np.ones(len(idx), bool)
    z_, y_ = pos[:, :, 2], pos[:, :, 1]
    d = (y_[:, 1] - y_[:, 2]) * (z_[:, 0] - z_[:, 2]) + (z_[:, 2] - z_[:, 1]) * (y_[:, 0] - y_[:, 2])
    ok = np.abs(d) > 1e-12
    d = np.where(ok, d, 1.0)
    for sign in (1, -1):
        rows = np.flatnonzero(centre[:, 0] * sign > 0)
        if len(rows) < 2:
            continue
        rows = rows[
            np.argsort(centre[rows, 2])
        ]  # (by z: a block of rows is a narrow band, and only the triangles that reach into it are looked at)
        zlo, zhi = z_[rows].min(1), z_[rows].max(1)
        for k in range(0, len(rows), 256):
            r = rows[k : k + 256]
            lo, hi = centre[r[0], 2], centre[r[-1], 2]
            cols = rows[
                (zhi >= lo - 1e-6) & (zlo <= hi + 1e-6)
            ]  # the triangles of that side over which the rows are looked at
            pz, py = centre[r, 2][:, None], centre[r, 1][:, None]
            l1 = (
                (y_[cols, 1] - y_[cols, 2]) * (pz - z_[cols, 2]) + (z_[cols, 2] - z_[cols, 1]) * (py - y_[cols, 2])
            ) / d[cols]
            l2 = (
                (y_[cols, 2] - y_[cols, 0]) * (pz - z_[cols, 2]) + (z_[cols, 0] - z_[cols, 2]) * (py - y_[cols, 2])
            ) / d[cols]
            l3 = 1 - l1 - l2
            inside = ok[cols] & (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            x = sign * (l1 * pos[cols, 0, 0] + l2 * pos[cols, 1, 0] + l3 * pos[cols, 2, 0])
            outer = np.where(inside, x, -np.inf).max(1)
            keep[r] = sign * centre[r, 0] >= outer - SKIN_DEPTH
    return {int(k) for k in idx[keep]}


def door_pick(frame, seed_zs, outlined=frozenset(), outlines=None, islands=True):
    """The doors: each door by its own shut line (door_island); a LOD whose mesh has no such line gets, from each
    door's seed, the triangles that face sideways up to the mesh's own seams, and where that runs past the door box
    the door box itself, cut to its edges."""
    z0, z1, y0, y1 = frame["door"]
    yc = (y0 + y1) / 2
    box = ((2, z0, True), (2, z1, False), (1, y0, True), (1, y1, False))

    def pick(section, sub, pool, tris):
        if not tris:
            return None
        n = _normals(pool, tris)
        found: set = set()
        data = _triangle_data(pool, tris)
        outward = n[:, 0] * np.sign(data[1][:, 0]) > -0.1  # not an inner face of the door's shell
        outer_only = lambda picked: _skin_only(pool, tris, {k for k in picked if outward[k]})  # noqa: E731
        per_side: dict = {1: set(), -1: set()}
        for z in seed_zs if islands and section.name.lower() == "body" else ():
            for sign in (1, -1):
                island = door_island(frame, z, sign, data, tris, n)
                if island:
                    per_side[sign] |= island
        for sign in (1, -1):  # a door whose shut line was not found on one side: the other side's outline, mirrored
            if not per_side[sign] and per_side[-sign]:
                inside = _inside(_outline(data[0], per_side[-sign]), data[1][:, 2], data[1][:, 1])
                per_side[sign] = set(
                    np.flatnonzero(inside & (data[1][:, 0] * sign > 0.4) & (n[:, 0] * sign >= 0.2)).tolist()
                )
        found = per_side[1] | per_side[-1]
        if found:
            return outer_only(found), ()
        if sub.lod in outlined:
            return None  # this LOD has its doors outlined (the skirt and the quarter are not the door)
        if outlines and any(outlines.values()):
            # a coarser LOD without the shut line: the triangles inside the finer LOD's outline (centres, by side)
            centres = np.array([np.mean([pool[i].position for i in tri], axis=0) for tri in tris]).reshape(-1, 3)
            pickedc = set()
            for sign, segments in outlines.items():
                if segments:
                    hit = (
                        _inside(segments, centres[:, 2], centres[:, 1])
                        & (centres[:, 0] * sign > 0.4)
                        & (n[:, 0] * sign >= 0.2)
                    )
                    pickedc |= set(np.flatnonzero(hit).tolist())
            return (outer_only(pickedc), ()) if pickedc else None
        if section.name.lower() != "body":
            return None  # no outline anywhere: only the body panel gets the door box
        centres = np.array([np.mean([pool[i].position for i in tri], axis=0) for tri in tris])
        inside = (
            (np.abs(centres[:, 0]) > 0.4)
            & (centres[:, 2] > z0 - 0.5)
            & (centres[:, 2] < z1 + 0.5)
            & (centres[:, 1] > y0 - 0.5)
            & (centres[:, 1] < y1 + 0.5)
        )
        side = n[:, 0] * np.sign(centres[:, 0]) >= (_wall_facing or SIDE_FACING)
        if not (inside & side).any():
            return None
        ok = side & (np.abs(centres[:, 0]) > 0.4) & (centres[:, 1] <= belt_y(frame, centres[:, 2]) + 0.12)
        seeds = [(z, yc, s) for z in seed_zs for s in (1, -1)]
        picked, c = _flood(section, sub, ok, seeds)
        if not picked:
            return None  # no door in this subsection (a skirt, a fender): nothing
        # the door's own skin: a wheel-arch flare stands out of it and is joined to it
        depth = np.abs(c[:, 0])
        med = {}
        for s in (1, -1):
            ks = [k for k in picked if c[k, 0] * s > 0]
            if ks:
                med[s] = float(np.median(depth[ks]))
        skin = ok.copy()
        for k in range(len(tris)):
            s = 1 if c[k, 0] > 0 else -1
            if s in med and depth[k] > med[s] + DOOR_STAND:
                skin[k] = False
        trimmed, c2 = _flood(section, sub, skin, seeds)
        if len(trimmed) >= 0.8 * len(
            picked
        ):  # a curved door bulges past the median: then it is no flare, keep it whole
            picked, c = trimmed, c2
        in_box = lambda k: z0 - 0.6 <= c[k, 2] <= z1 + 0.9 and y0 - 0.2 <= c[k, 1] <= y1 + 0.2  # noqa: E731  (a coupe's door runs ahead of its window)
        if picked and all(in_box(k) for k in picked):
            return outer_only(picked), (
                (2, z1 + 0.04, False),
            )  # an SUV's rear door joins its quarter panel: cut at the door's end
        return outer_only({k for k in range(len(tris)) if inside[k] and side[k]}), box

    return pick


def roof_pick(frame, drop=0.12, facing=ROOF_FACING, wide=0.05, level=None, groove=GROOVE):
    """The roof panel: the roof's up-facing triangles joined to its middle over the panel triangles (not the slivers
    of its shut lines and creases), between the windscreen's top and the rear glass's, cut to those two lines. drop: how far below the roof's top
    (m) a triangle may be (a roof that slopes away needs more); facing: the least normal.y; wide: how far (m) beyond the roof's half width;
    groove: the narrowest triangle (m) taken (the roof on a pillar has slivers that are part of the panel); level: cut the white at exactly this far (m) below the roof's top, where the roof runs down a pillar (a stair of whole triangles otherwise)."""
    zf, zr = min(frame["z_ws"], frame["z_rg"]), max(frame["z_ws"], frame["z_rg"])
    top = frame["roof_y"]
    planes = ((2, zf, True), (2, zr, False)) + (((1, top - level, True),) if level else ())

    def pick(section, sub, pool, tris):
        if not tris:
            return None
        n = _normals(pool, tris)
        _, centres, height, near = _triangle_data(pool, tris)
        up = (n[:, 1] >= facing) & (centres[:, 1] >= top - drop) & (np.abs(centres[:, 0]) < frame["half"] + wide)
        if not up.any():
            return None
        ok = up & (height >= groove)
        # the middle of the roof: the nearest panel triangle to (the glass lines' middle, the top, the centre line)
        d = (centres[:, 2] - (zf + zr) / 2) ** 2 + (centres[:, 1] - top) ** 2 + centres[:, 0] ** 2
        d[~ok] = np.inf
        k = int(np.argmin(d))
        if not np.isfinite(d[k]):
            return None
        picked = {k}
        stack = [k]
        while stack:
            for u in near.get(stack.pop(), ()):
                if u not in picked and ok[u]:
                    picked.add(u)
                    stack.append(u)
        return picked, planes

    return pick


THIN_WHITE = 0.04  # a coarse LOD with a smaller share of its body paint white than this has lost its doors


def _thin_lods(sections):
    """The coarse LODs (2 and up) with next to no white door: {lod}, from the white panels' share of each LOD's paint and white."""
    white: dict = {}
    paint: dict = {}
    for s_ in sections:
        for sub in s_.subsections:
            if sub.material == "dsf_paintpanel":
                white[sub.lod] = white.get(sub.lod, 0) + len(sub.indices) // 3
            else:
                m_ = fm.resolve(s_, sub)
                if m_.role == fm.PAINT and m_.family == fm.NODAMAGE and m_.kind in ("textured", "tiling"):
                    paint[sub.lod] = paint.get(sub.lod, 0) + len(sub.indices) // 3
    return {
        lod
        for lod, n in paint.items()
        if lod > 1 and n >= 300 and white.get(lod, 0) < THIN_WHITE * (n + white.get(lod, 0))
    }


TRIM_FACING = 0.0  # (trim is picked even when it only half faces the side: a handle recess, a seal)
TRIM_WHITE = (
    "matte_colors",
    "black",
    "misc",
    "frame",
)  # the trim materials a drawn white shape takes along (the door's handle, strips and edges)


def _trim_white(sections, frame, shapes, clear, own, tweaks):
    """The trim triangles (not paint: handles, strips, door edges) inside the livery file's drawn white shapes made white too, as the shape is drawn
    ("trim_white" in the car's entry sets the materials; [] turns it off). Returns (sections, triangles moved)."""
    materials = tuple(tweaks.get("trim_white", TRIM_WHITE))
    shapes = [b for b in shapes if not b.get("snap")]
    if not materials or not shapes:
        return sections, 0
    # "trim_facing" in the car's entry: the trim taken only where it faces the side this much (the MP4-12C's front arch lip, black trim
    # facing the wheel inside the door outline, went white at TRIM_FACING's 0)
    facing = tweaks.get("trim_facing", TRIM_FACING)
    return whiten(
        sections,
        fill_pick(frame, shapes, facing),
        exclude=clear,
        within=[r for b in shapes for r in _regions(frame, b)],
        lods=own,
        materials=materials,
    )


def paint_doors_roof(sections, frame, kind, tweaks=None):
    seeds = frame["door_seeds"] if "suv" in kind else frame["door_seeds"][:1]  # the first door only, but an SUV's both
    own = sorted(
        {sub.lod for s in sections for sub in s.subsections} - set(FOLLOW_LODS)
    )  # (the LODs the door finder and the shapes work on; the LODs in FOLLOW_LODS copy the finest's white)
    tweaks = tweaks or {}
    if "door_up" in tweaks or "door_down" in tweaks:  # the door box is taller than the window's find of it
        z0, z1, y0, y1 = frame["door"]
        frame["door"] = (z0, z1, y0 - tweaks.get("door_down", 0.0), y1 + tweaks.get("door_up", 0.0))
        frame["belt_up"] = tweaks.get("door_up", 0.0)
    if tweaks.get("door_poly"):
        # the door is the shape the livery file draws (a door outline marked on the car): no door finder, and the badge in its middle
        shape = {"poly": tweaks["door_poly"]}
        zs, ys = [p[0] for p in shape["poly"]], [p[1] for p in shape["poly"]]
        frame["door_centre"] = ((min(zs) + max(zs)) / 2, (min(ys) + max(ys)) / 2, max(zs) - min(zs), max(ys) - min(ys))
        clear = [r for b in tweaks.get("clear", ()) for r in _regions(frame, b)]
        sections, doors = whiten(
            sections, fill_pick(frame, shape), exclude=clear, within=_regions(frame, shape), lods=own
        )
        sections, more = _fill_white(sections, frame, tweaks.get("fill", ()), tweaks.get("clear", ()), clear, own)
        doors += more
        sections, more = _trim_white(sections, frame, [shape, *tweaks.get("fill", ())], clear, own, tweaks)
        doors += more
        roof = 0
        if kind == "regular" and not tweaks.get("no_roof"):
            sections, roof = whiten(
                sections,
                roof_pick(
                    frame,
                    tweaks.get("roof_drop", 0.12),
                    tweaks.get("roof_facing", ROOF_FACING),
                    tweaks.get("roof_wide", 0.05),
                    tweaks.get("roof_level"),
                    tweaks.get("roof_groove", GROOVE),
                ),
                exclude=clear,
            )
        sections, more = follow_finest(sections, frame)
        return sections, doors + more, roof
    outlined, outlines, centre = (
        (frozenset(), None, None) if tweaks.get("door_box") else door_lods(sections, frame, seeds)
    )
    if centre:
        frame["door_centre"] = centre  # where the badge goes
    elif tweaks.get(
        "star_centre_box"
    ):  # the door is the door box: the badge goes in the middle of it (not at the window's seed)
        bz0, bz1, by0, by1 = frame["door"]
        frame["door_centre"] = ((bz0 + bz1) / 2, (by0 + by1) / 2 + 0.03, bz1 - bz0, by1 - by0)
    pick = door_pick(frame, seeds, outlined, outlines, islands=not tweaks.get("door_box"))
    if "door_cut" in tweaks:
        a, b = tweaks["door_cut"]
        cut = ((2, _span_z(frame, a), True), (2, _span_z(frame, b), False))
        inner = pick
        pick = lambda section, sub, pool, tris: _with_planes(inner(section, sub, pool, tris), cut)  # noqa: E731
    clear = [r for b in tweaks.get("clear", ()) for r in _regions(frame, b)]
    sections, doors = whiten(sections, pick, exclude=clear, lods=own)
    if not tweaks.get("door_box") and (thin := [t for t in _thin_lods(sections) if t not in FOLLOW_LODS]):
        # a coarse LOD whose mesh has no door outline the door finder follows gets next to no white (the car is black from a distance:
        # the Shift view, other cars): the door box takes it there
        sections, more = whiten(
            sections,
            door_pick(frame, seeds, frozenset(), None, islands=False),
            exclude=clear,
            lods=thin,
            kinds=("textured", "tiling"),
        )
        doors += more
    if tweaks.get("door_union"):  # then what the door box takes of the paint that is left (a door found only in part)
        sections, more = whiten(
            sections, door_pick(frame, seeds, frozenset(), None, islands=False), exclude=clear, lods=own
        )
        doors += more
    sections, more = _fill_white(sections, frame, tweaks.get("fill", ()), tweaks.get("clear", ()), clear, own)
    doors += more
    sections, more = _trim_white(sections, frame, tweaks.get("fill", ()), clear, own, tweaks)
    doors += more
    roof = 0
    if kind == "regular" and not tweaks.get("no_roof"):  # the roof stays black on an interceptor, and on an SUV
        sections, roof = whiten(
            sections,
            roof_pick(
                frame,
                tweaks.get("roof_drop", 0.12),
                tweaks.get("roof_facing", ROOF_FACING),
                tweaks.get("roof_wide", 0.05),
                tweaks.get("roof_level"),
                tweaks.get("roof_groove", GROOVE),
            ),
            exclude=clear,
        )
    sections, more = follow_finest(sections, frame)
    if not tweaks.get("door_box") and (bare := _thin_lods(sections) & set(FOLLOW_LODS)):
        # a LOD that copies LOD 1's white and took none of it (its triangles are so big none is half inside: the SL65's LOD 3, a black car from a few
        # metres): the door box takes it, as it takes the other coarse LODs
        sections, extra = whiten(
            sections,
            door_pick(frame, seeds, frozenset(), None, islands=False),
            exclude=clear,
            lods=bare,
            kinds=("textured", "tiling"),
        )
        more += extra
    return sections, doors + more, roof


def _box_edges(frame, box):
    """(z0, z1, y0, y1) of a tweak box: in metres (zm, ym) or as fractions of the door (z, y; see CAR_TWEAKS)."""
    if "zm" in box:
        return float(box["zm"][0]), float(box["zm"][1]), float(box["ym"][0]), float(box["ym"][1])
    _, _, sill, belt = frame["door"]
    return (
        _span_z(frame, box["z"][0]),
        _span_z(frame, box["z"][1]),
        sill + box["y"][0] * (belt - sill),
        sill + box["y"][1] * (belt - sill),
    )


def _extent(sections, axis):
    pts = [_positions(s, sub) for s in sections for sub in s.subsections if sub.lod == 1]
    pts = np.concatenate([p for p in pts if len(p)])
    return [round(float(pts[:, axis].min()), 4), round(float(pts[:, axis].max()), 4)]


def _span_z(frame, f):
    """z at fraction f of the front window's low span."""
    a, b = frame["door_spans"][0]
    return a + f * (b - a)


def _with_planes(chosen, planes):
    return (chosen[0], (*chosen[1], *planes)) if chosen and chosen[0] else chosen


_SAMPLES = np.array(
    [(i / 4, j / 4, (4 - i - j) / 4) for i in range(5) for j in range(5 - i)]
)  # (15 points over a triangle)


def follow_finest(sections, frame):
    """The LODs in FOLLOW_LODS made to match LOD 1's white: each of their paint triangles on a side of the car becomes white when at least half of it
    is white on LOD 1 (the white drawn into a side view of the car, one grid cell to FOLLOW_RES). Their triangles are few and big, so the door finder and
    the livery shapes (made on LOD 1) gave them wedges and gaps. Returns (sections, triangles moved)."""
    from PIL import Image, ImageDraw

    tris = []
    for section in sections:
        if section.name.lower().startswith(NO_WHITE):
            continue
        for sub in section.subsections:
            if sub.lod == 1 and sub.material == "dsf_paintpanel" and sub.triangles():
                verts = section.vertices_for(sub)
                corners = np.array([v.position for v in verts])[np.array(sub.triangles())]
                n = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
                side = np.abs(n[:, 0]) / np.maximum(np.linalg.norm(n, axis=1), 1e-12) >= SIDE_FACING
                keep = sorted(
                    _skin_only(verts, sub.triangles(), set(np.flatnonzero(side).tolist()))
                )  # (the outer skin: not the door's inner shell or its shut-line faces)
                if keep:
                    tris.append(corners[keep])
    if not tris:
        return sections, 0
    white = np.concatenate(tris)  # (triangles, 3 corners, xyz)
    z0, y1 = float(white[:, :, 2].min()), float(white[:, :, 1].max())
    size = (int((white[:, :, 2].max() - z0) / FOLLOW_RES) + 2, int((y1 - white[:, :, 1].min()) / FOLLOW_RES) + 2)
    left = white[:, :, 0].mean(1) < 0
    masks = {}
    for side in (True, False):
        image = Image.new("L", size, 0)
        draw = ImageDraw.Draw(image)
        for t in white[left == side]:
            draw.polygon([((z - z0) / FOLLOW_RES, (y1 - y) / FOLLOW_RES) for z, y in zip(t[:, 2], t[:, 1])], fill=1)
        masks[side] = np.array(image, bool)
    base = fill_pick(frame, {"zm": [-9.0, 9.0], "ym": [-1.0, 3.0]})

    def pick(section, sub, pool, tris):
        chosen = base(section, sub, pool, tris)
        if not chosen:
            return None
        idx = sorted(chosen[0])
        corners = np.array([[pool[i].position for i in tris[k]] for k in idx])
        points = (corners[:, None, :, :] * _SAMPLES[None, :, :, None]).sum(2)  # (triangles, samples, xyz)
        ix = ((points[:, :, 2] - z0) / FOLLOW_RES).astype(int)
        iy = ((y1 - points[:, :, 1]) / FOLLOW_RES).astype(int)
        valid = (
            (ix >= 0) & (ix < size[0]) & (iy >= 0) & (iy < size[1])
        )  # (a point outside the white's extent is not white)
        ix, iy = np.clip(ix, 0, size[0] - 1), np.clip(iy, 0, size[1] - 1)
        side = corners[:, :, 0].mean(1) < 0
        inside = (valid & np.where(side[:, None], masks[True][iy, ix], masks[False][iy, ix])).mean(1)
        take = {k for k, share in zip(idx, inside) if share >= 0.5}
        return (take, ()) if take else None

    return whiten(sections, pick, lods=FOLLOW_LODS)


def _fill_white(sections, frame, boxes, clear_boxes, clear, lods):
    """The fill boxes' white: the ones cut to their shape are one pass (a livery with hundreds of brush shapes takes one walk over the car,
    not one each), a snap box takes whole triangles in its own."""
    moved = 0
    for brush in (False, True):
        cut = [b for b in boxes if not b.get("snap") and bool(b.get("cell")) == brush]
        if cut:
            # (a brush mark is the last word on its cells: only a brush cut-out beats it, not a clear shape drawn before)
            out = [r for b in clear_boxes if b.get("cell") for r in _regions(frame, b)] if brush else clear
            sections, more = whiten(
                sections,
                fill_pick(frame, cut),
                exclude=out,
                lods=lods,
                within=[r for b in cut for r in _regions(frame, b)],
            )
            moved += more
    for box in boxes:
        if box.get("snap"):
            sections, more = whiten(sections, fill_pick(frame, box), exclude=clear, lods=lods)
            moved += more
    return sections, moved


def fill_pick(frame, box, facing=None):
    """The body paint on both sides that touches the box or shape (see CAR_TWEAKS, LIVERY_FILE): its triangles; the
    cutting to the shape is whiten's `within`."""
    facing = _wall_facing or SIDE_FACING if facing is None else facing
    regions = [r for b in box for r in _regions(frame, b)] if isinstance(box, list) else _regions(frame, box)
    if not regions:
        return lambda section, sub, pool, tris: None
    z0, z1 = min(b[0] for _, b in regions), max(b[1] for _, b in regions)
    y0, y1 = min(b[2] for _, b in regions), max(b[3] for _, b in regions)

    def pick(section, sub, pool, tris):
        if not tris or section.name.lower() != "body":
            return None
        pts = np.array([[pool[i].position for i in tri] for tri in tris])  # (triangles, 3 corners, xyz)
        n = _normals(pool, tris)
        lo, hi = pts.min(1), pts.max(1)  # a triangle that reaches into the shape is cut to it, whatever its middle
        hit = (np.abs(pts[:, :, 0]).mean(1) > 0.4) & (n[:, 0] * np.sign(pts[:, :, 0].mean(1)) >= facing)
        hit &= (hi[:, 2] > z0) & (lo[:, 2] < z1) & (hi[:, 1] > y0) & (lo[:, 1] < y1)
        if not hit.any():
            return None
        chosen = set(np.flatnonzero(hit).tolist())
        # "wall_facing" of -1 or less: every face in the shape, those under another too (the channels between the 512 TR's strakes)
        return (chosen if facing <= -1 else _skin_only(pool, tris, chosen)), ()

    return pick


def _grouped_section(name, groups, lods, sections, lod_filter=None):
    """A section of flat-colour pieces: groups {rgb: [triangle ((x, y, z) x3), normal]} on every LOD of `lods`."""
    verts: list[carbin.Vertex] = []
    parts = {}
    for key, tris in groups.items():
        idx = []
        for (a, b, c), normal in tris:
            base = len(verts)
            for p in (a, b, c):
                verts.append(
                    carbin.Vertex(tuple(float(v) for v in p), (0.5, 0.5), (0.5, 0.5), tuple(float(v) for v in normal))
                )
            idx += [base, base + 1, base + 2]
        parts[key] = idx
    subs = []
    for lod in sorted(lods):
        if lod_filter is not None and not lod_filter(lod):
            continue
        for key, idx in parts.items():
            technique = panel_name(key[1], SIREN_TECHNIQUE) if isinstance(key[0], str) else panel_name(key)
            subs.append(carbin.SubSection(technique, lod, 4, (0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0), list(idx)))
    if not subs or not verts:
        return None
    lo = tuple(min(v.position[k] for v in verts) for k in range(3))
    hi = tuple(max(v.position[k] for v in verts) for k in range(3))
    version = sections[0].version if sections else 0
    return carbin.Section(name, (0.0, 0.0, 0.0), lo, hi, list(verts), list(verts), subs, version)


def _grouped_by_lod(name, per_lod, sections):
    """A section of flat-colour pieces with its own groups on each LOD: per_lod {lod: {rgb: [triangle ((x, y, z) x3), normal]}}."""
    verts: list[carbin.Vertex] = []
    subs = []
    for lod, groups in sorted(per_lod.items()):
        for key, tris in groups.items():
            idx = []
            for (a, b, c), normal in tris:
                base = len(verts)
                for p in (a, b, c):
                    verts.append(
                        carbin.Vertex(
                            tuple(float(v) for v in p), (0.5, 0.5), (0.5, 0.5), tuple(float(v) for v in normal)
                        )
                    )
                idx += [base, base + 1, base + 2]
            if idx:
                technique = panel_name(key[1], SIREN_TECHNIQUE) if isinstance(key[0], str) else panel_name(key)
                subs.append(carbin.SubSection(technique, lod, 4, (0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0), idx))
    if not subs or not verts:
        return None
    lo = tuple(min(v.position[k] for v in verts) for k in range(3))
    hi = tuple(max(v.position[k] for v in verts) for k in range(3))
    version = sections[0].version if sections else 0
    return carbin.Section(name, (0.0, 0.0, 0.0), lo, hi, list(verts), list(verts), subs, version)


def _quant(rgb):
    return tuple(min(255, int(round(v / 24.0)) * 24) for v in rgb)


# The vanilla cop's six roof siren lamps (light table of the Crown Victoria cop): x of the lamp in the bar,
# flags (function 0x0d / 0x0f Siren, colour byte 0 or 6, phase byte) and the way it faces (car space).
SIREN_SPECS = (
    (-0.56, 0x0F00000B, (-1.0, 0.0, 0.0)),
    (-0.22, 0x0D00000F, (0.0, 0.0, -1.0)),
    (-0.07, 0x0D00000E, (0.0, 0.0, 1.0)),
    (0.07, 0x0D06000E, (0.0, 0.0, 1.0)),
    (0.21, 0x0D06000F, (0.0, 0.0, -1.0)),
    (0.56, 0x0F06000A, (1.0, 0.0, 0.0)),
)


# built-in lights (own_lights): the end each lamp's lenses are at, its way along z in Forza space (0: the roof and the sides)
OWN_LIGHT_ENDS = {0: 0.0, 1: 1.0, 2: -1.0, 3: -1.0, 4: 1.0, 5: 0.0}
SIREN_ORDER = (1, 4, 0, 5, 2, 3)  # which modules get a light entry first: one of each colour, then the ends


def roof_heights(sections, xs, zs, lod=1, facing=0.3):
    """The height of the car's top surface at the points (xs[i], zs[i]) (Forza space): the highest up-facing body
    triangle over each, NaN where there is none."""
    xs, zs = np.asarray(xs, float), np.asarray(zs, float)
    out = np.full(len(xs), np.nan)
    x0, x1, z0, z1 = xs.min() - 0.05, xs.max() + 0.05, zs.min() - 0.05, zs.max() + 0.05
    for s in sections:
        for sub in s.subsections:
            if sub.lod != lod:
                continue
            pool = s.vertices_for(sub)
            for tri in sub.triangles():
                a, b, c = (np.array(pool[i].position) for i in tri)
                n = np.cross(b - a, c - a)
                ln = np.linalg.norm(n)
                if ln < 1e-12 or abs(n[1]) / ln < facing:
                    continue
                if (
                    max(a[0], b[0], c[0]) < x0
                    or min(a[0], b[0], c[0]) > x1
                    or max(a[2], b[2], c[2]) < z0
                    or min(a[2], b[2], c[2]) > z1
                ):
                    continue
                # barycentric test of every sample in the xz projection
                d = (b[2] - c[2]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[2] - c[2])
                if abs(d) < 1e-12:
                    continue
                l1 = ((b[2] - c[2]) * (xs - c[0]) + (c[0] - b[0]) * (zs - c[2])) / d
                l2 = ((c[2] - a[2]) * (xs - c[0]) + (a[0] - c[0]) * (zs - c[2])) / d
                l3 = 1 - l1 - l2
                inside = (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
                if inside.any():
                    y = l1 * a[1] + l2 * b[1] + l3 * c[1]
                    out[inside] = np.fmax(out[inside], y[inside])
    return out


BAR_LENGTH_SHARE = 0.55  # of the roof's length (windscreen top to rear glass top): the longest the bar may be
LENS_MIN = 70  # brightest channel of a lightbar colour that is a lens
# Per-car corrections, keyed by a lowercase part of the car's folder name (what a review of the car in game asked for).
# bar_forward replaces BAR_FORWARD for that car; bar_lift raises the bar by that many metres.
# star_centre_box: with door_box, the star is centred on the door box, not on the window's seed.
# ram_bar: the Charger cop's push bar on the front bumper.
# door_cut (a, b): the door's white is cut to the part of the front window's span between a and b (0 the window's
#   front edge low down, 1 its rear edge; a door runs past both).
# fill [{"z": (a, b), "y": (a, b)}]: more white, on the body paint inside this box of both sides, cut to its edges (z as
#   door_cut; y from the door's sill 0 to its belt 1).
# wheel_dark: the rims' light texels (above 150 of 255) are scaled by this. no_roof: the roof stays black. door_union: the door box's white as well as the shut-line door's. door_up, door_down:
#   metres the door box reaches higher / lower than the window's find of it. door_box: the door is the door box cut to its edges, not found by its shut line (a
#   car whose shut line leads round the wrong panel).
CAR_TWEAKS = {
    "x5m": {"bar_forward": 0.29},
    "explorer": {"bar_forward": 0.24},
    "corvettestingray": {"agency": "sfpd"},
    "vipersrt10_03": {"wheel_dark": 0.12, "door_box": True, "star_centre_box": True},
    "911gt2": {"bar_forward": 0.26, "bar_lift": -0.04},
    "cayenne": {"bar_forward": 0.30, "door_union": True, "door_down": 0.1, "door_up": 0.04},
    "nsxr": {"door_box": True},
    "s2000": {"door_box": True},
    "gallardo": {"door_union": True},
    "lp7004": {"door_box": True},
    "murcielago": {"door_union": True},
    "reventon": {"door_union": True},
    "rx8": {"door_box": True, "star_dz": -0.13},  # (the badge forward: at the middle of the door, not of the window)
    "zondacinque": {"star_scale": 0.85},
    "shelbygt500_10": {"star_scale": 0.85},  # (the badge reached over the door's top edge)
    "f50_95": {
        "star_scale": 0.65,
        "star_dy": -0.09,
    },  # (its door is big: the badge came out most of the door's height; and it sat high)
    "one77": {"star_scale": 0.7},
    "q7": {"black_trim": ("misc", 0.9)},
    "sal_s7": {"door_box": True},
    "mcl_f1": {"door_box": True},
    # (its door has a step across the middle, 22 cm over the sill: the badge goes on the flat part under it)
    "gum_apollos": {"door_box": True, "star_scale": 0.67, "star_dy": -0.106},
    "f430scuderia": {"door_box": True},
    "m3e92": {"no_roof": True},
    "370z": {"no_roof": True},
    "chargerrt_69": {"roof_drop": 0.4, "roof_facing": 0.3, "roof_wide": 0.3},
    "camaross_69": {"no_roof": True},  # a soft top: no white roof
    "gsx_70": {
        "roof_drop": 0.3,
        "roof_facing": 0.1,
        "roof_wide": 0.2,
        "roof_level": 0.22,
        "roof_groove": 0.0,
    },  # the roof runs down the C-pillars: white to a clean line there
    "alf_8c": {"door_cut": (-0.2, 5)},
    "vipersrt10": {
        "wall_facing": 0.7
    },  # the door's whole shut line is sloped wall triangles in the body paint: not white (as the editor's WALL_NX)
    "ttrs": {"fill": [{"z": (-0.1, 1.0), "y": (0.7, 1.1)}]},
    "rs6": {"fill": [{"z": (0.95, 1.12), "y": (0.0, 1.0)}]},
}


# tools/batches/police-livery.json, written by the livery editor (tools/livery_editor.py), keyed by the car's folder name
# in lower case, in the same form (its keys replace the car's CAR_TWEAKS ones), with boxes in metres ({"zm": (a, b), "ym": (a, b)}, the car's own coordinates) and:
# A box may instead be a shape, {"poly": [[z, y], ...]} (metres, a simple closed outline). clear [box]: the white is cut
#   out of these (doors, roof, fill alike); in a fill, "snap": true takes whole triangles instead of cutting at its edges.
LIVERY_FILE = REPO / "tools" / "batches" / "police-livery.json"


def base_tweaks(name):
    """The car's CAR_TWEAKS entry alone (not the livery file's): what a conversion that is not a police car's reads (the file is an input of every car
    that reads it: an edit of it would convert the whole fleet again)."""
    name = name.lower()
    return next((v for k, v in CAR_TWEAKS.items() if k in name), {})


CELL = 0.000625  # m: the livery editor's brush cell (z, y): one pixel of its picture
CELL_TOLERANCE = 1.0  # samples (the outline is kept to half of it, a quarter of a cell: a bigger one left cells on a shape's edge out): how far the painted shape's outline may be simplified (a long fan of slivers would cut every white triangle into many pieces)


def cell_boxes(runs):
    """Regions (triangles, in metres) for the editor's brush cells: runs [[j, i0, i1], ...] (row j, cells i0..i1 inclusive) as a mask, its outline
    (the mask's marching squares, simplified to 0.6 cell) triangulated. The regions follow the painted shape's edge, however many cells it has."""
    runs = list(runs)
    if not runs:
        return []
    import numpy as np

    from dsfforza.convert import cutout

    i0, i1 = min(r[1] for r in runs) - 1, max(r[2] for r in runs) + 1
    j0, j1 = min(r[0] for r in runs) - 1, max(r[0] for r in runs) + 1
    mask = np.zeros(
        (j1 - j0 + 1, i1 - i0 + 1), bool
    )  # (padded by an empty cell all round) rows from the top (the highest j)
    for j, a, b in runs:
        mask[j1 - j, a - i0 : b - i0 + 1] = True
    # (each cell is 2 x 2 samples: the outline runs half-way between samples, so one sample per cell would cut a single cell or a one-cell line to a
    # diamond, half its size)
    tris, _ = cutout._fork_mask_triangles(
        np.kron(mask, np.ones((2, 2), bool)).tolist(), 0.0, 0.0, CELL_TOLERANCE / 2, exact=True
    )
    return [{"poly": [[(i0 + x / 2) * CELL, (j1 + 1 - y / 2) * CELL] for x, y in t], "cell": True} for t in tris]


def tweaks_for(name):
    tw = _tweaks_for(name)
    cells = tw.get("cells")
    if not cells:
        return tw
    tw = dict(tw)
    for key in ("fill", "clear"):
        tw[key] = [*tw.get(key, ()), *cell_boxes(cells.get(key, ()))]
    return tw


def _tweaks_for(name):
    name = name.lower()
    try:
        edited = json.loads(LIVERY_FILE.read_text(encoding="utf-8")) if LIVERY_FILE.exists() else {}
    except (OSError, ValueError):
        edited = {}
    base = next((v for k, v in CAR_TWEAKS.items() if k in name), {})
    return {**base, **edited[name]} if name in edited else base


BAR_FORWARD = 0.40  # where on that length the bar's middle stands (0 at the windscreen)
BAR_WIDTH_SHARE = 0.9  # of the roof's half width where the bar stands
BAR_ROOF_DROP = 0.10  # m: the roof's edge is where its top surface is this far below its highest


def lightbar(sections, lods, frame, assets, bar_forward=BAR_FORWARD, bar_lift=0.0, bar_y=None):
    """The vanilla cop's lightbar on the roof, scaled to the roof's width: (sections police_siren0..5, one per
    siren lamp so each can carry its light, [siren dicts: section, position, direction, flags in the sections'
    space]) or None. bar_y: the height (m) its feet stand at on a car with no roof under it (the Z4 sDrive28i's roll hoops)."""

    def thin(
        p,
    ):  # a sliver of the roof's trim that the box round the lamps took in with the bar (the long lines at its ends)
        q = np.array(p)
        area = np.linalg.norm(np.cross(q[1] - q[0], q[2] - q[0])) / 2
        longest = max(np.linalg.norm(q[i] - q[(i + 1) % 3]) for i in range(3))
        return longest > 0 and 2 * area / longest < GROOVE

    bar = [t for t in assets["bar"] if not thin(t[0])]
    if not bar:
        return None
    pts = np.array([t[0] for t in bar])
    flat = pts.reshape(-1, 3)
    lo, hi = flat.min(0), flat.max(0)
    centre_x = float((lo[0] + hi[0]) / 2)
    centre_z = float((lo[2] + hi[2]) / 2)
    zf, zr = min(frame["z_ws"], frame["z_rg"]), max(frame["z_ws"], frame["z_rg"])
    length = float(hi[2] - lo[2])
    zc0 = zf + bar_forward * (zr - zf)
    # the roof's width where the bar stands: across the car, the top surface within BAR_ROOF_DROP of its highest
    cross = np.linspace(-frame["half"] - 0.25, frame["half"] + 0.25, 41)
    across = roof_heights(sections, cross, np.full(len(cross), zc0))
    if np.isfinite(across).any():
        near = across >= np.nanmax(across) - BAR_ROOF_DROP
        while (
            near.sum() < 3 and np.isfinite(across[~near]).sum() >= 3
        ):  # an aerial (the Aygo's), not the roof: under 10 cm wide
            across[near] = np.nan
            near = across >= np.nanmax(across) - BAR_ROOF_DROP
        roof_half = float(np.abs(cross[near]).max())
    else:
        roof_half = frame["half"]
    scale = min(
        1.0,
        BAR_WIDTH_SHARE
        * min(roof_half, frame["half"])
        / max(1e-3, float(max(abs(lo[0] - centre_x), abs(hi[0] - centre_x)))),
        BAR_LENGTH_SHARE * (zr - zf) / max(length, 1e-3),
    )
    zc = max(zc0, zf + 0.06 + 0.5 * scale * length)
    # the bar stands on its two feet (its lowest points, one each side): on the roof under them
    low = flat[flat[:, 1] <= lo[1] + 0.02]
    feet = [float(np.mean(low[low[:, 0] * sgn > 0][:, 0] - centre_x)) for sgn in (1, -1) if (low[:, 0] * sgn > 0).any()]
    xs, zs = [], []
    for fx in feet:
        for dz in (-0.4, 0.0, 0.4):
            xs.append(scale * fx)
            zs.append(zc + dz * scale * length)
    heights = roof_heights(sections, xs, zs) if xs else np.array([])
    heights = heights[np.isfinite(heights)]
    base = (float(heights.min()) if len(heights) else frame["roof_y"]) - 0.004 + bar_lift
    if bar_y is not None:
        base = bar_y
    by_module: dict = {}
    for p, nrm, rgb in bar:
        # the bar is the vanilla one (+z forward, +x left); Forza space has its front at -z and Placement turns it 180 degrees
        # about y, so it goes in turned the same way: it comes out as the vanilla bar, the lights' directions and phases
        # on the sides and ends the vanilla cop has them
        tri = tuple(
            (-scale * (q[0] - centre_x), base + scale * (q[1] - lo[1]), zc - scale * (q[2] - centre_z)) for q in p
        )
        x = float(np.mean([q[0] for q in p])) - centre_x
        module = min(range(len(SIREN_SPECS)), key=lambda i: abs(SIREN_SPECS[i][0] - x))
        q = _quant(rgb)
        key = ("siren", q) if max(q) >= LENS_MIN else q  # a lit lens (blue, red or clear) glows; the housing stays flat
        nm = np.mean(nrm, axis=0)
        by_module.setdefault(module, {}).setdefault(key, []).append((tri, np.array([-nm[0], nm[1], -nm[2]])))
    out, sirens = [], []
    y = base + scale * 0.7 * float(hi[1] - lo[1])
    for module, groups in sorted(by_module.items()):
        name = f"police_siren{module}"
        section = _grouped_section(name, groups, lods, sections)
        if section is None:
            continue
        out.append(section)
        x, flags, direction = SIREN_SPECS[module]
        # Forza space (Placement turns it): the vanilla position and direction turned 180 degrees about y
        sirens.append(
            {
                "section": name,
                "position": (-scale * x, y, zc),
                "direction": (-direction[0], direction[1], -direction[2]),
                "flags": flags,
            }
        )
    return (out, sirens) if out else None


def own_lights(sections):
    """A police car's built-in lights as its sirens: the sections police_siren0..5 it came with (nfs_hp.Builder.beacons), one a siren
    lamp. Same return as lightbar's, but no new sections; None for a car without."""
    sirens = []
    for section in sections:
        if not section.name.startswith("police_siren"):
            continue
        module = int(section.name[len("police_siren") :])
        x, y, z = np.mean([v.position for v in section.lod_vertices], axis=0)
        end = OWN_LIGHT_ENDS[module]
        direction = (0.0, 0.0, end) if end else (math.copysign(1.0, x), 0.0, 0.0)
        flags = SIREN_SPECS[module][1]
        sirens.append(
            {
                "section": section.name,
                "position": (float(x), float(y), float(z)),
                "direction": direction,
                "flags": flags,
            }
        )
    return ([], sirens) if sirens else None


def _centre_component(mask):
    """The 4-connected piece of `mask` that holds the centre (or the nearest filled pixel to it)."""
    h, w = mask.shape
    ys, xs = np.nonzero(mask)
    if not len(ys):
        return mask
    k = int(np.argmin((ys - h / 2) ** 2 + (xs - w / 2) ** 2))
    seen = np.zeros_like(mask)
    stack = [(int(ys[k]), int(xs[k]))]
    seen[stack[0]] = True
    while stack:
        y, x = stack.pop()
        for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                seen[ny, nx] = True
                stack.append((ny, nx))
    return seen


STAR_UP = 3  # the badge's picture (about 150 texels across) is drawn at this many times its size, smoothed, so the outlines of the
#   flat geometry are the badge's curves and not its texel steps


def _star_masks(assets):
    from PIL import Image

    src = Image.fromarray(np.asarray(assets["star"], dtype=np.uint8), "RGBA")
    img = np.array(src.resize((src.width * STAR_UP, src.height * STAR_UP), Image.BICUBIC), dtype=np.int16)
    alpha = _centre_component(img[..., 3] >= 128)  # the badge only: its picture's neighbours are other decals
    bright = (img[..., :3].min(axis=2) >= 150) & alpha
    pad = lambda m: np.pad(m, 1)  # noqa: E731
    fill = img[alpha & ~bright][:, :3]
    colour = tuple(int(v) for v in np.median(fill, axis=0)) if len(fill) else STAR_FILL  # the vanilla badge's navy
    return pad(alpha), pad(bright), colour


def _components(mask):
    """The 4-connected pieces of `mask`, largest first (boolean arrays)."""
    h, w = mask.shape
    seen = np.zeros_like(mask)
    pieces = []
    for y0, x0 in zip(*np.nonzero(mask)):
        if seen[y0, x0]:
            continue
        piece = np.zeros_like(mask)
        stack = [(int(y0), int(x0))]
        seen[y0, x0] = piece[y0, x0] = True
        while stack:
            y, x = stack.pop()
            for ny, nx in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= ny < h and 0 <= nx < w and mask[ny, nx] and not seen[ny, nx]:
                    seen[ny, nx] = piece[ny, nx] = True
                    stack.append((ny, nx))
        pieces.append(piece)
    return sorted(pieces, key=lambda m: -int(m.sum()))


BARY = (
    np.array([(i, j, 4 - i - j) for i in range(5) for j in range(5 - i)], dtype=float) / 4
)  # the 15 points of a triangle the door's surface is tried at


def _fit_surface(flat, surface, sign, tol, depth, lift):
    """The badge's triangles `flat` ((z, y) x3 each) fitted to the door's surface: [(corners' (z, y) (3, 2), corners' x (3,))]. A triangle
    is split in four (up to `depth` times) while the surface at any of its 15 sample points is further than `tol` from its plane
    (a character line is a ridge a few cm wide: the corners and edge middles step over it); one that is still sunk at the end is raised
    to stand 2 mm clear (the badge is `lift` above its corners' x)."""
    out = []
    todo = np.array(flat, dtype=float).reshape(-1, 3, 2)
    for level in range(depth + 1):
        if not len(todo):
            break
        n = len(todo)
        cx = surface(sign, todo[:, :, 0].ravel(), todo[:, :, 1].ravel()).reshape(n, 3)
        pts = np.einsum("sk,nkc->nsc", BARY, todo)
        sx = surface(sign, pts[:, :, 0].ravel(), pts[:, :, 1].ravel()).reshape(n, -1)
        dev = sx - cx @ BARY.T
        bad = np.abs(dev).max(1) > tol
        for k in range(n):
            if not bad[k]:
                out.append((todo[k], cx[k]))
            elif level == depth:
                out.append(
                    (todo[k], cx[k] + min(STAR_MAX_RAISE, max(0.0, float(dev[k].max()) - lift + 0.002)))
                )  # (a few mm, not the crease's whole height: a star floating a few cm off the door crumbles at an angle)
        pieces = []
        for k in np.flatnonzero(bad) if level < depth else ():
            a, b, c = todo[k]
            ab, bc, ca = (a + b) / 2, (b + c) / 2, (c + a) / 2
            pieces += [(a, ab, ca), (ab, b, bc), (ca, bc, c), (ab, bc, ca)]
        todo = np.array(pieces, dtype=float).reshape(-1, 3, 2)
    return out


def _on_pieces(base, pieces):
    """`pieces` (corners (3, 2), x (3,)) with each corner's x taken from the `base` pieces' planes where the corner lies over one (barycentric): the
    outline and lettering stand on the navy star, whatever the fit raised it to. A corner over none keeps its own x."""
    if not base:
        return pieces
    tri = np.array([c for c, _ in base])  # (n, 3, 2)
    xs = np.array([x for _, x in base])  # (n, 3)
    z_, y_ = tri[:, :, 0], tri[:, :, 1]
    d = (y_[:, 1] - y_[:, 2]) * (z_[:, 0] - z_[:, 2]) + (z_[:, 2] - z_[:, 1]) * (y_[:, 0] - y_[:, 2])
    ok = np.abs(d) > 1e-12
    d = np.where(ok, d, 1.0)
    out = []
    for corners, own in pieces:
        x = np.array(own, dtype=float)
        for k in range(3):
            pz, py = corners[k]
            l1 = ((y_[:, 1] - y_[:, 2]) * (pz - z_[:, 2]) + (z_[:, 2] - z_[:, 1]) * (py - y_[:, 2])) / d
            l2 = ((y_[:, 2] - y_[:, 0]) * (pz - z_[:, 2]) + (z_[:, 0] - z_[:, 2]) * (py - y_[:, 2])) / d
            l3 = 1 - l1 - l2
            inside = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
            if inside.any():
                j = int(np.argmax(inside))
                x[k] = l1[j] * xs[j, 0] + l2[j] * xs[j, 1] + l3[j] * xs[j, 2]
        out.append((corners, x))
    return out


def star_decals(sections, lods, frame, assets, paint_x):
    """The badge on both doors: a dark star and its white outline and lettering, as flat geometry. Every LOD has its own, set on
    that LOD's own door surface (STAR_LAYERS: the lettering only on the finer ones)."""
    from dsfforza.convert import cutout

    black_mask, white_mask, navy = _star_masks(assets)
    ring_mask = _components(white_mask)[0]
    masks = {"navy": (black_mask, navy), "ring": (ring_mask, WHITE), "letters": (white_mask & ~ring_mask, WHITE)}
    ys, xs = np.nonzero(black_mask)  # the star itself (the picture around it is empty): its size and middle
    sw, sh = int(xs.max() - xs.min() + 1), int(ys.max() - ys.min() + 1)
    cx, cy = (int(xs.max()) + int(xs.min())) / 2 + 0.5, (int(ys.max()) + int(ys.min())) / 2 + 0.5
    z0, z1, y0, y1 = frame["door"]
    # the middle and size of the first door's outline (door_pick), else of its window
    zc, yc, dz, dy = frame.get("door_centre") or (frame["door_seeds"][0], (y0 + y1) / 2 + 0.03, z1 - z0, y1 - y0)
    size = STAR_SIZE
    if dz > 0.05 and dy > 0.05:  # the badge's share of the door, or less when the door is small
        size = min(STAR_SHARE_W * dz, STAR_SHARE_H * dy * sw / sh)
    size = min(max(size, STAR_SIZE_RANGE[0]), STAR_SIZE_RANGE[1]) * frame.get("star_scale", 1.0)
    zc += frame.get("star_dz", 0.0)
    yc += frame.get("star_dy", 0.0)
    per_px = size / max(1, sw)
    reach = 0.7 * size + 0.05  # m: the door's surface is read this far from the badge's middle
    shapes = {
        layer: cutout._fork_mask_triangles(masks[layer][0].tolist(), 0.0, 0.0, 0.8 * STAR_UP)[0] for layer in masks
    }
    per_lod: dict = {}
    for lod in sorted(lods):
        layers = STAR_LAYERS.get(max(lod, 1), STAR_LAYERS[5])
        lifts = STAR_LIFT.get(max(lod, 1), STAR_LIFT[5])
        tol, depth = STAR_SPLIT.get(max(lod, 1), STAR_SPLIT[5])
        surface = door_surface(
            sections, frame, paint_x, lods=(max(lod, 1),), region=(zc - reach, zc + reach, yc - reach, yc + reach)
        )
        if frame.get("star_bridge"):
            half = size / 2
            surface = _bridged(surface, frame["star_bridge"], (zc - half, zc + half, yc - half, yc + half))
        for attempt in range(
            5
        ):  # a door that is all creases: the tolerance is eased until the badge is within its LOD's share, at last not split at all
            groups: dict = {}
            for sign in (1, -1):  # +x side: image right is -z (front); -x side: +z
                navy_pieces: list = []
                for layer in ("navy", "ring", "letters"):
                    if layer not in layers:
                        continue
                    rgb, lift = masks[layer][1], lifts[0] if layer == "navy" else lifts[1]
                    flat = [
                        [(zc + (-sign) * (px - cx) * per_px, yc - (py - cy) * per_px) for (px, py) in tri]
                        for tri in shapes[layer]
                    ]
                    pieces = _fit_surface(flat, surface, sign, tol, 0 if attempt == 4 else depth, lift)
                    if layer == "navy":
                        navy_pieces = pieces
                    else:  # the outline and the lettering stand on the navy star, wherever it was raised to clear the door
                        pieces = _on_pieces(navy_pieces, pieces)
                    for corners, xs in pieces:
                        pts = [
                            (sign * (float(x) + lift), float(y), float(z)) for (z, y), x in zip(corners, xs)
                        ]  # on the door's own surface there
                        normal = (float(sign), 0.0, 0.0)
                        a, b, c = np.array(pts)
                        if np.dot(np.cross(b - a, c - a), normal) < 0:
                            pts = [pts[0], pts[2], pts[1]]
                        groups.setdefault(rgb, []).append((tuple(pts), normal))
            if sum(len(t) for t in groups.values()) <= STAR_MAX_TRIANGLES.get(max(lod, 1), STAR_MAX_TRIANGLES[5]):
                break
            tol *= 1.6
        per_lod[lod] = groups
    return _grouped_by_lod("police_star", per_lod, sections)


def door_surface(sections, frame, paint_x, lods=(1,), region=None):
    """A function (sign, z, y) -> the body's outermost |x| at those points (arrays) on the door, from the side-facing triangles of `lods`
    around the door (a curved door, the Veyron's, is not a plane); the flat door_surface_x where no triangle covers the point."""
    z0, z1, y0, y1 = region or tuple(
        frame["door"]
    )  # (the badge's own area: the door box can be one window of the car's)
    tris = {1: [], -1: []}
    for s in sections:
        name = s.name.lower()
        if "glass" in name or name.startswith(("wheel", "tire", "mirror", "police")):
            continue
        for sub in s.subsections:
            if sub.lod not in lods:
                continue
            pool = s.vertices_for(sub)
            for t in sub.triangles():
                p = np.array([pool[i].position for i in t], dtype=np.float64)
                if (
                    p[:, 2].max() < z0 - 0.2
                    or p[:, 2].min() > z1 + 0.2
                    or p[:, 1].max() < y0 - 0.2
                    or p[:, 1].min() > y1 + 0.2
                ):
                    continue  # (a big panel that runs past the door counts: its middle may be outside)
                n = np.cross(p[1] - p[0], p[2] - p[0])
                size = float(np.linalg.norm(n))
                for sign in (1, -1):
                    # on that side of the car and facing out (not a seat, an inner panel, a handle's edge)
                    if (p[:, 0] * sign > 0.4).all() and size > 1e-12 and sign * n[0] / size >= SURFACE_FACING:
                        tris[sign].append(p)
    arrays = {sign: np.array(v) if v else np.zeros((0, 3, 3)) for sign, v in tris.items()}

    def at(sign, z, y):
        """The surface's |x| at the points (z, y): arrays (or numbers) of one length."""
        zs, ys = np.atleast_1d(np.asarray(z, dtype=float)), np.atleast_1d(np.asarray(y, dtype=float))
        out = np.full(len(zs), float(paint_x[sign]))
        a = arrays[sign]
        if len(a):
            z_, y_ = a[:, :, 2], a[:, :, 1]
            d = (y_[:, 1] - y_[:, 2]) * (z_[:, 0] - z_[:, 2]) + (z_[:, 2] - z_[:, 1]) * (y_[:, 0] - y_[:, 2])
            ok = np.abs(d) > 1e-12
            d = np.where(ok, d, 1.0)
            for k in range(0, len(zs), 256):
                pz, py = zs[k : k + 256, None], ys[k : k + 256, None]
                # barycentric coordinates of each point in each triangle's (z, y) projection
                l1 = ((y_[:, 1] - y_[:, 2]) * (pz - z_[:, 2]) + (z_[:, 2] - z_[:, 1]) * (py - y_[:, 2])) / d
                l2 = ((y_[:, 2] - y_[:, 0]) * (pz - z_[:, 2]) + (z_[:, 0] - z_[:, 2]) * (py - y_[:, 2])) / d
                l3 = 1 - l1 - l2
                inside = ok & (l1 >= -1e-6) & (l2 >= -1e-6) & (l3 >= -1e-6)
                x = np.where(inside, sign * (l1 * a[:, 0, 0] + l2 * a[:, 1, 0] + l3 * a[:, 2, 0]), -np.inf).max(1)
                out[k : k + 256] = np.where(np.isfinite(x), x, out[k : k + 256])
        return out

    return at


def _bridged(surface, reach, region, step=0.01):
    """One flat plane over `surface` in `region` (z0, z1, y0, y1), for the badge of a ribbed door: a stiff sign that lies across the 512 TR's
    strakes, not a film that follows each. The plane is the ribs' own (fitted to the surface with its gaps up to 2 * reach high closed),
    moved out until no rib stands through it."""
    zz, yy = np.meshgrid(
        np.arange(region[0], region[1] + step, step), np.arange(region[2] - reach, region[3] + reach + step, step)
    )
    n = round(reach / step)
    planes = {}
    for sign in (1, -1):
        g = surface(sign, zz.ravel(), yy.ravel()).reshape(zz.shape)
        top = np.lib.stride_tricks.sliding_window_view(np.pad(g, ((n, n), (0, 0)), mode="edge"), 2 * n + 1, axis=0).max(
            -1
        )
        a = np.column_stack([np.ones(zz.size), zz.ravel(), yy.ravel()])
        plane = np.linalg.lstsq(a, top.ravel(), rcond=None)[0]
        plane[0] += float((top.ravel() - a @ plane).max())
        planes[sign] = plane

    def at(sign, z, y):
        c, along, up = planes[sign]
        return c + along * np.atleast_1d(np.asarray(z, dtype=float)) + up * np.atleast_1d(np.asarray(y, dtype=float))

    return at


def door_surface_x(sections, frame):
    """The body's outermost x on each side at the door's middle."""
    _z0, _z1, y0, y1 = frame["door"]
    zc, yc = frame["door_seeds"][0], (y0 + y1) / 2
    best = {1: 0.0, -1: 0.0}
    for s in sections:
        if "glass" in s.name.lower() or s.name.lower().startswith(("wheel", "tire", "mirror")):
            continue
        for sub in s.subsections:
            if sub.lod != 1:
                continue
            p = _positions(s, sub)
            near = p[(np.abs(p[:, 2] - zc) < 0.2) & (np.abs(p[:, 1] - yc) < 0.2)]
            if len(near):
                best[1] = max(best[1], float(near[:, 0].max()))
                best[-1] = max(best[-1], float(-near[:, 0].min()))
    return best


def ram_bar_asset(archive=None) -> list:
    """The vanilla Charger cop's push bar: its triangles [[(x, y, z) x3, (nx, ny, nz) x3]...] (+z forward, +x left, the
    car's units), read from the game once, then from the cache. The bar is the dark (GLOBAL_Chassis_Simple) geometry in
    front of the Charger's nose (z above 2.36 m), which is the frame of two uprights and cross bars and its feet."""
    path = CACHE / RAMBAR_FILE
    if path.exists():
        return json.loads(path.read_text())
    from dsfforza.game import car_render as cr
    from dsfforza.game import game_paths

    archive = game_paths.vanilla(archive, quiet=True)
    scene = cr.load_scene(archive, CHARGER_SPOOL, interior=False, entry="full", physical=True)
    centre = scene.pos.mean(1)
    dark = [
        i
        for i, m in enumerate(scene.materials)
        if str(getattr(m, "name", getattr(m, "path", m))).endswith("GLOBAL_Chassis_Simple.matxml")
    ] or [3]
    sel = np.isin(scene.mat, dark) & (centre[:, 2] > 2.36)
    out = [[scene.pos[t].tolist(), scene.nrm[t].tolist()] for t in np.flatnonzero(sel)]
    CACHE.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out))
    return out


RAMBAR_WIDTH_SHARE = 0.62  # of the front bumper's width: how wide the Charger cop's push bar is made on a car (it was 40% on the cop itself and looked small)
RAMBAR_HEIGHT_RATIO = 0.9  # the bar's height scale against its width scale (a wide bar need not be as tall)
RAMBAR_MAX_HEIGHT = 0.62  # m: the tallest the bar gets
RAMBAR_MAX_DEPTH_SCALE = 1.3  # its depth (the feet that go back to the bumper) grows no more than this
RAMBAR_STANDOFF = 0.12  # m: the bar's front stands this far ahead of the bumper's nose at its height (the Charger cop's is 7 cm; the NFS cops' 15 or more)
RAMBAR_FOOT = 0.05  # m: the bar stands this far above the bumper's lowest point
BULLBAR_COLOUR = (14, 14, 16)  # flat dark, like the police black
BULLBAR_TUBE = 0.022  # m: half a tube's thickness
BULLBAR_GAP = 0.05  # m: the bar's front stands this far ahead of the bumper's
BULLBAR_WIDTH = 0.62  # of the bumper's half width
BULLBAR_SECTION = (
    "bumperFbullbar"  # named as a front bumper part: the damage plan puts it on the bumper's record (host.section_rule)
)
BULLBAR_LOD_MAX = 3  # the finer LODs only


def _box(x0, x1, y0, y1, z0, z1):
    """Triangles ((a, b, c), outward normal) of an axis-aligned box, wound so (b - a) x (c - a) points along the normal."""
    lo, hi = (x0, y0, z0), (x1, y1, z1)
    tris = []
    for axis, sign in ((0, 1), (0, -1), (1, 1), (1, -1), (2, 1), (2, -1)):
        a1, a2 = [i for i in range(3) if i != axis]
        quad = []
        for u, v in ((lo[a1], lo[a2]), (hi[a1], lo[a2]), (hi[a1], hi[a2]), (lo[a1], hi[a2])):
            p = [0.0, 0.0, 0.0]
            p[axis], p[a1], p[a2] = (hi if sign > 0 else lo)[axis], u, v
            quad.append(tuple(p))
        n = np.zeros(3)
        n[axis] = sign
        for tri in ((quad[0], quad[1], quad[2]), (quad[0], quad[2], quad[3])):
            if float(np.dot(np.cross(np.subtract(tri[1], tri[0]), np.subtract(tri[2], tri[0])), n)) < 0:
                tri = (tri[0], tri[2], tri[1])
            tris.append((tri, n))
    return tris


def bullbar(sections, lods):
    """A push bar on the front bumper (a frame of two bars across, posts between, and stubs back to the bumper), flat dark,
    as a section named like a front bumper part so it follows the bumper's panel like the vanilla cops' bars; or None
    when the car has no front bumper section. Forza space: x across, y up, the front at -z."""
    pts = [
        _positions(s, sub)
        for s in sections
        if s.name.lower().startswith("bumperf") and not s.name.lower().startswith("bumperframe")
        for sub in s.subsections
        if sub.lod == min(x.lod for x in s.subsections)
    ]
    pts = [p for p in pts if len(p)]
    if not pts:
        return None
    flat = np.concatenate(pts)
    lo, hi = flat.min(0), flat.max(0)
    height = float(hi[1] - lo[1])
    if height < 0.15:
        return None
    r = BULLBAR_TUBE
    half = BULLBAR_WIDTH * float(min(abs(lo[0]), abs(hi[0])) if lo[0] < 0 < hi[0] else (hi[0] - lo[0]) / 2)
    zf = float(lo[2]) - BULLBAR_GAP
    y_top, y_low = float(lo[1]) + 0.78 * height, float(lo[1]) + 0.38 * height
    tris = []
    for y in (y_top, y_low):  # the two bars across
        tris += _box(-half, half, y - r, y + r, zf - r, zf + r)
    for x in (-half, -0.35 * half, 0.35 * half, half):  # posts between them
        tris += _box(x - r, x + r, y_low - r, y_top + r, zf - r, zf + r)
    for x in (-half, 0.0, half):  # stubs back to the bumper
        for y in (y_top, y_low):
            tris += _box(x - r, x + r, y - r, y + r, zf + r, float(lo[2]) + 0.05)
    section = _grouped_section(
        BULLBAR_SECTION, {BULLBAR_COLOUR: tris}, lods, sections, lambda lod: lod <= BULLBAR_LOD_MAX
    )
    return section


def ram_bar(sections, lods, frame, asset):
    """The Charger cop's push bar on the front bumper (the DSF Charger's is the only one used, whatever the car), as wide as a
    share of the bumper, standing its feet above the bumper's base and its front a hand ahead of the bumper's nose where it
    is, flat dark, as a section named like a front bumper part (it follows the bumper's panel); or None. Forza space: the
    front at -z."""
    pts = [
        _positions(s, sub)
        for s in sections
        if s.name.lower().startswith("bumperf") and not s.name.lower().startswith("bumperframe")
        for sub in s.subsections
        if sub.lod == min(x.lod for x in s.subsections)
    ]
    pts = [p for p in pts if len(p)]
    if not pts or not asset:
        return None
    flat = np.concatenate(pts)
    lo, hi = flat.min(0), flat.max(0)
    if float(hi[1] - lo[1]) < 0.15:
        return None
    vp = np.array([t[0] for t in asset]).reshape(-1, 3)
    v_lo, v_hi = vp.min(0), vp.max(0)
    sx = RAMBAR_WIDTH_SHARE * float(hi[0] - lo[0]) / max(1e-3, float(v_hi[0] - v_lo[0]))
    sy = min(sx * RAMBAR_HEIGHT_RATIO, RAMBAR_MAX_HEIGHT / max(1e-3, float(v_hi[1] - v_lo[1])))
    sz = min(sx, RAMBAR_MAX_DEPTH_SCALE)
    y_bottom = float(lo[1]) + RAMBAR_FOOT
    y_top = y_bottom + sy * float(v_hi[1] - v_lo[1])
    # the bumper's nose where the bar stands (not a splitter's lip at the edge of the bar's x and y span)
    band = flat[
        (np.abs(flat[:, 0]) <= 0.5 * sx * float(v_hi[0] - v_lo[0])) & (flat[:, 1] >= y_bottom) & (flat[:, 1] <= y_top)
    ]
    nose = float(band[:, 2].min()) if len(band) else float(lo[2])
    z_front = nose - RAMBAR_STANDOFF
    tris = []
    for p, nrm in asset:
        tri = tuple(
            (-sx * q[0], y_bottom + sy * (q[1] - float(v_lo[1])), z_front + sz * (float(v_hi[2]) - q[2])) for q in p
        )
        nm = np.mean(nrm, axis=0)
        tris.append((tri, np.array([-nm[0], nm[1], -nm[2]])))
    return _grouped_section(BULLBAR_SECTION, {BULLBAR_COLOUR: tris}, lods, sections, lambda lod: lod <= BULLBAR_LOD_MAX)


AGENCY_BY_KIND = {"interceptor": "fbi", "interceptor-suv": "sfpd"}  # every other kind is a highway patrol car


def agency_of(kind, tweaks=None):
    """ "chp" (the regular cars), "fbi" (the interceptors), "sfpd" (the Raptor and what a car's tweaks name): sets the livery."""
    return (tweaks or {}).get("agency") or AGENCY_BY_KIND.get(kind, "chp")


def apply(sections, archive=None, kind="regular", tweaks=None, agency=None):
    """(sections with the livery, the badge and the lights, report). agency: see agency_of (None: SFPD, the game's own look)."""
    from dsfforza.convert import police_agency

    agency = agency or "sfpd"
    global _wall_facing  # noqa: PLW0603
    _wall_facing = (tweaks or {}).get("wall_facing")
    sections = drop_pieces(sections, (tweaks or {}).get("drop", ()))
    sections = black_parts(sections, (tweaks or {}).get("black_parts", ()))
    sections = keep_black(sections, (tweaks or {}).get("black", ()))
    frame = car_frame(sections, (tweaks or {}).get("door_poly"))
    if frame is None:
        return sections, {"kind": kind, "agency": agency, "white_triangles": 0, "lightbar": False, "star": False}
    assets = vanilla_assets(archive)
    extra = []
    paint_by_lod: dict = {}  # the body paint triangles on each LOD (before the white takes some): what the white is a share of
    for s_ in sections:
        for sub in s_.subsections:
            m_ = fm.resolve(s_, sub)
            if m_.role == fm.PAINT and m_.family == fm.NODAMAGE and m_.kind == "textured":
                paint_by_lod[sub.lod] = paint_by_lod.get(sub.lod, 0) + len(sub.indices) // 3
    if agency == "fbi":  # a black car: no white doors or roof
        doors = roof = 0
    else:
        sections, doors, roof = paint_doors_roof(sections, frame, kind, tweaks)
    if (tweaks or {}).get(
        "black_trim"
    ):  # (a trim that is not the paint and stays dark on a police car: the Q7's roof rails)
        sections, _ = black_trim(sections, *tweaks["black_trim"])
    lods = {sub.lod for s in sections for sub in s.subsections}
    white_by_lod = {}  # the white panel triangles on each LOD (a LOD with none shows a black car at a distance)
    for s_ in sections:
        for sub in s_.subsections:
            if sub.material == "dsf_paintpanel":
                white_by_lod[sub.lod] = white_by_lod.get(sub.lod, 0) + len(sub.indices) // 3
    bar = own_lights(sections)
    if bar is not None:
        pass
    elif agency == "fbi":
        bar = police_agency.slicktop(sections, lods, frame)
    else:
        bar = lightbar(
            sections,
            lods,
            frame,
            assets,
            (tweaks or {}).get("bar_forward", BAR_FORWARD),
            (tweaks or {}).get("bar_lift", 0.0),
            (tweaks or {}).get("bar_y"),
        )
    sirens = list(bar[1]) if bar is not None else []
    if bar is not None:
        extra.extend(bar[0])
    paint_x = door_surface_x(sections, frame)
    frame["star_scale"] = (tweaks or {}).get(
        "star_scale", 1.0
    )  # (tweaks: a smaller badge on a small door, the badge moved along the door)
    frame["star_dz"] = (tweaks or {}).get("star_dz", 0.0)
    frame["star_dy"] = (tweaks or {}).get("star_dy", 0.0)  # (the badge moved up or down the door, m)
    frame["star_bridge"] = (tweaks or {}).get("star_bridge", 0.0)  # (m: gaps between ribs the badge lies across)
    if agency == "fbi":
        sections, more, moved = police_agency.fbi_livery(sections, lods, frame, paint_x)
        extra.extend(more)
        doors += moved
        star = None
    elif agency == "chp":
        star = police_agency.chp_badge(sections, lods, frame, paint_x)
    else:
        star = star_decals(sections, lods, frame, assets, paint_x)
    if star is not None:
        extra.append(star)
    guard = bullbar(sections, lods) if (tweaks or {}).get("bullbar") else None
    if (tweaks or {}).get("ram_bar"):
        guard = ram_bar(sections, lods, frame, ram_bar_asset(archive))
    if guard is not None:
        extra.append(guard)
    return [*sections, *extra], {
        "bullbar": guard is not None,
        "kind": kind,
        "agency": agency,
        "white_triangles": doors + roof,
        "white_by_lod": white_by_lod,
        "paint_by_lod": paint_by_lod,
        "doors": doors,
        "roof": roof,
        "lightbar": bar is not None,
        "sirens": sirens,
        "star": star is not None,
        "frame": {  # what the livery editor draws on (tools/livery_editor.py)
            "door": [round(v, 4) for v in frame["door"]],
            "spans": [[round(v, 4) for v in s] for s in frame["door_spans"]],
            "roof_y": round(frame["roof_y"], 4),
            "z_ws": round(frame["z_ws"], 4),
            "z_rg": round(frame["z_rg"], 4),
            "z_range": _extent(sections, 2),
            "y_range": _extent(sections, 1),
        },
    }
