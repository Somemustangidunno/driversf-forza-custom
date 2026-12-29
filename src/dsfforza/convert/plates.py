"""Licence plates for converted Forza cars (research/plates.md).

How vanilla DSF cars draw their plates (confirmed-static, all 150 vanilla cars):

- Every plate is a flat quad (2 to 66 triangles) drawn with the shared paint
  material (GLOBAL_Chassis in the full entry, GLOBAL_Chassis_LOD1 in the
  exterior; 255 of 272 plates; the rest GLOBAL_LOD_Chrome or
  GLOBAL_Chassis_Simple), whose texture is the shared 1024 x 512 atlas
  00122b73d1fa1227. UV0 covers the "SAN FRANCISCO / DRV SF" plate in that
  atlas: u 0.4929..0.5986, v 0.8867..0.9971 (texels 505..613 x 454..510),
  upright (v grows downwards on the plate), read from outside: on a rear plate
  u grows towards -x, on a front plate towards +x (DSF +x is the car's left).
- The quad is about 0.26 x 0.12 m (median; 0.23 to 0.37 wide), vertical or
  following the panel's tilt, a few millimetres proud of the panel.
- Vertex semantics are the panel's: s9 = the bumper (front: role 35 on 121 of
  129; rear: 36 on 73, boot lid 5 on 34, chassis 38 on 32), s12 crush targets
  and s5 normal deltas like the surrounding bumper, UV1 on the bumper's tile
  of the scratch atlas, sky term about 0.5. The plate is in part 0 and in the
  panel's own MODL part, so it crushes, swings and falls off with its panel.
- 130 vanilla cars have front and rear plates, 11 rear only, 1 front only,
  8 none (trucks, buses, buggies).

Forza cars mostly have no plate geometry: in tools/batches/testdrive.txt only
DOD_Durango_99 and CHE_Express2500Cargo_05 carry plate quads (technique
`numberplate`); `numplate` is the plate lamp (a thin strip above the plate),
not the plate. So the plate is placed on the Forza body:

1. a Forza `numberplate` quad at that end, if there is one (its place and
   size; the Forza quad is dropped);
2. else, at the rear, Forza's plate pocket: a recess with walls on both sides and
   above or below, measured by rays from the centre line (pockets); the one a
   plate lamp (`numplate`) lights, else the one seen from the most rows; a plate
   lamp without a pocket sets the height the next steps start from (#408);
3. else the plate recess or mounting face: a depth map of the body seen from
   behind / in front (1 cm cells, LOD 1), searched for a flat (plane fit
   under 3 mm RMS), paint/trim-covered window of plate size near the
   centreline, facing out of the end (up by at most 39 degrees, down by at
   most 22: never under a bumper's overhang), preferring windows whose border steps outwards (a recess) and
   heights near the host's plate (the host's plate height mapped by the body
   boxes; a recess up to WIDE_BAND away when there is neither a recess nor a
   flat face nearer); the window is then centred on the recess and the plate
   shrunk to fit it;
4. else near the host's plate height, x = 0, pushed out to the nearest surface
   in front (a plate on a bracket), tilted and bent back at its centre line to
   rest on the face as closely as it can (rest): the height where the
   plate hugs the face, hides no badge, lamp, glass or exhaust and sits on one
   section and material (fallback_height).

An end gets a plate only if the host has one there (vanilla trucks and buggies
have none at the front, a few cars none at the front: the host is the most
similar vanilla car). The plate becomes a synthetic body section
`<surface section>_plate_front|rear` (technique PLATE_TECHNIQUE) on every body
LOD, so the rest of the converter treats it like Forza geometry: paint
material (forza2dsf), damage panels by the surface section's rule
(src/dsfforza/convert/damage/: bumper, boot lid or nearest body panel), crush targets and
decal UV1 from the host. Per LOD the plate moves out if that LOD's surface
comes forward of it.

    uv run dsff plates plan out/cache/fh1/NIS_370Z_10 --host 227 [--png out/plates/370z.png]
    uv run dsff plates host <archive> --id 227
"""

from __future__ import annotations

import argparse
import copy
import dataclasses
import math
import sqlite3
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from dsfforza.convert.dsf_common import PAINT, PAINT_LOD1, SHARED_ATLAS_MATERIALS
from dsfforza.formats import carbin

PLATE_TECHNIQUE = "dsf_plate"
SECTION_SUFFIX = "_plate_"  # <surface>_plate_front / _plate_rear
# The plate in the shared paint atlas 00122b73d1fa1227: u0, v0, u1, v1 (texels 505..613 x 454..510).
PLATE_UV = (0.4929, 0.8867, 0.5986, 0.9971)
# Shared DSF plate resources (confirmed-static across all 150 vanilla vehicles in
# out/vanilla/Install/dngvehicles.sp; research/host-free-mesh.md, Part A):
# - Full entry: GLOBAL_Chassis (139/153 plate submodels; GPCH passes [14, 15, 2, 16..19, 7]).
# - Exterior entry: GLOBAL_Chassis_LOD1 (140/148 plate submodels; GPCH [26, 27, 10, 28..32]).
# - Shared 1024x512 DXT1 chassis atlas holding the "SAN FRANCISCO / DRV SF" plate at PLATE_UV.
PLATE_MATERIAL_FULL = PAINT
PLATE_MATERIAL_EXTERIOR = PAINT_LOD1
PLATE_ATLAS_TEXTURE = bytes.fromhex("00122b73d1fa1227")
# Vanilla stride-32 plate vertex declaration (148/153 full, 142/148 exterior submodels):
# (semantic, components, type): s0 int16x4 pos+sky, s8 f16x4 UV0+UV1, s9 u8x4, s5 u8x4 normal, s12 f16x4 crush.
PLATE_STRIDE = 32
PLATE_VDCL = ((0, 4, 1), (8, 4, 8), (9, 4, 2), (5, 4, 6), (12, 4, 8))
# Unscratched clean corner of SSIC 00122b6db3fa1227 (median across 100/148 clean-corner vanilla plate
# submodels, 1,086 vertices; range u 0.9702..0.9995, v 0.0002..0.0235; research/host-free-mesh.md).
PLATE_CLEAN_UV1 = (0.9836, 0.0119)
# Standard DSF San Francisco plate dimensions and relative body-box height (y - y_min) / (y_max - y_min):
# exact 150-car vanilla fleet medians (front n=131: 0.2598 x 0.1230 m at 0.1988; rear n=141:
# 0.2603 x 0.1221 m at 0.3248; passenger-car medians agree within 0.8 mm; research/host-free-mesh.md).
STANDARD_PLATE_SIZE = {"front": (0.2598, 0.1230), "rear": (0.2603, 0.1221)}
STANDARD_PLATE_REL_Y = {"front": 0.1988, "rear": 0.3248}
# Exact 150-car vanilla median baked sky term (s0.w / 4096) on plate vertices (research/host-free-mesh.md).
STANDARD_PLATE_SKY = 0.477
FORZA_PLATE_TECHNIQUES = ("numberplate",)
PX = 0.01  # depth-map cell (m)
# TODO(fit, #527): the search's remaining thresholds, bands and costs below (FLAT_RMS, COPLANAR,
# RECESS_STEP, BRACKET_TILT, OPENING, PRIOR_BAND..FLAT_BAND, WINDOW_MIN_FIT, fallback costs and margins,
# LOD_PUSH_LIMIT, POCKET_RISE/GAP/WALL/ROOM, upper bounds of POCKET_WIDTH/HEIGHT, the window
# search's score and walks, face_cells' 0.3 m) were set on named cars and show continuous
# distributions across the 721-car roster without clean physical gaps. FACE_DOWN, MAX_TILT,
# BEND_MAX, MIN_WIDTH, VANILLA_MIN_PLATE, VANILLA_PLATE_GROUND, POCKET_OFF_CENTRE, PROUD and
# PLATE_AO are derived from vanilla's plates; LAMP_REACH, POCKET_DEEP, POCKET_EMBLEM_DROP,
# LAMP_AIM_MIN, LAMP_DROP, UNBACKED_DROP and choose_pocket's flat-floor row count sit in
# measured 721-car roster gaps/distributions (research/plates.md, "Fitted-rule audit").
FLAT_RMS = 0.003  # plane-fit RMS of a usable mounting face
COPLANAR = 0.004  # recess region: within this of the plane
PROUD = 0.003  # plate in front of the face
RECESS_STEP = 0.004  # border cells this much nearer than the plane: recess wall
MAX_TILT = 0.8  # dd/dy of a plate facing up (about 39 degrees)
# ... and of one facing the road: vanilla plates face down by at most 0.36 (the '68
# Camaro's rear, the Countach's front) but one (the Stratos's front, 0.70), so a window
# under a bumper's overhang is no mounting face (the Golf GTI 16v Mk2's rear
# plate, -0.73, was invisible in game). A host whose own plate faces down further
# allows its own tilt.
FACE_DOWN = 0.4  # about 22 degrees
BRACKET_TILT = 0.25  # |dz/dy| of a fallback plate on a bracket (about 14 degrees)
# A fallback plate on a bumper that curves back towards the sides bends at its centre
# line, each half turned back by up to this dd/d|s|. Derived from all 150 vanilla cars
# (exact PLATE_UV face triangles, |nz| > 0.5): vanilla's steepest bent plate ('68 Camaro,
# 158 front) turns 23.65 deg between halves (11.825 deg per half, tan = 0.2094, 0.21 on
# rest()'s 0.01 grid; next Eldorado 149 at 0.1238; rear max 0.0463 / 5.31 deg on 135;
# research/plates.md, "Bent plates").
BEND_MAX = 0.21
OPENING = 0.1  # a cell this far behind the plate is a hole (grille, gap), not its face
PRIOR_BAND = 0.3  # recesses searched within this of the host's plate height (m)
WIDE_BAND = 0.5  # ... and within this when there is none nearer
FLAT_BAND = 0.15  # plain flat faces (no recess walls) only within this
WINDOW_MIN_FIT = 0.7  # window walks can stop early at a seam, even on a large face
# Fallback plates (fallback_height): cost per share of the plate over a badge, lamp or
# glass, and per share over other sections than its main one, against the gap (m)
# between plate and face.
HIDE_COST = 1.0
# The gap counts twice: a plate standing off its face by a few centimetres shows more
# than one across a section edge or a little off the host's height (with the gap
# at 1, shrinking or clearing an emblem's edge moved plates 3 to 7 cm off their faces).
GAP_COST = 2.0
# ... plus this once it hides more of a badge than HIDE_NONE (a cell or two of edge):
# even a sliver of an emblem shows (the Delta S4's front plate took its grille
# band over the Lancia shield's lower edge, 1.7% of it, for a cost of 0.008). Lamp and
# exhaust edges keep the share cost alone: the step put plates under bumpers, standing
# off by 3 to 7 cm, to clear the corner of a tail lamp (the Cougar Eliminator's rear).
HIDE_STEP = 0.02
HIDE_NONE = 0.005
# A fallback plate keeps this clear of lamps and their covers (about a plate frame):
# cells this near a lamp count as hidden. The Viper GTS-R's front plate sat between its
# lamp covers, touching both.
LAMP_MARGIN = 0.02
# A fallback plate whose best height still covers more than this share of a lamp,
# wing/spoiler, or exhaust has no mountable face at that end and gets none, as the
# Forza car has none (721-car roster gap: real road cars sit at 0.0%..5.3%, peak
# LOT_EvoraType124_10; obstructed race prototypes sit at 10.4%..34.6%, #251, #277).
LAMP_DROP = 0.1
# A fallback plate whose best resting pose leaves at least half its area unsupported
# (over an opening > OPENING, off the car, off face_cells, or over lamp/wing/exhaust/
# glass) has no solid mounting face at that end and gets none. Across all 721 cars:
# every road-car rear fallback sits at <= 20.0% unbacked (SPA_CodatroncaTS_10; next
# PAG_ZondaC12_99 17.4%), while open-diffuser race prototypes sit at 50.0%..100.0%;
# on the front, AUD_2_R15_11's open twin-pillar nose sits at 63.6% vs road cars
# <= 45.5% (DET_Pantera_71; empty 47.0%..63.6% gap; research/plates.md, #277).
UNBACKED_DROP = 0.5
# The lamp margin doesn't move a plate onto more than this share of an emblem's area (its
# strokes grown by a cell, so lettering counts whole) than the plate scored with the
# lamps' own cells alone covers: that plate stays. Kept clear of its rain light's edge,
# the Evora Type 124's rear plate went up over its EVORA letters (24% of their area, 5%
# of strokes) from its bumper face under the lamp.
EMBLEM_AREA = 0.15
# A fallback plate may shrink to fit between a badge and an edge: scales tried, the
# cost per unit of shrink, and the narrowest plate (vanilla's: 0.23 m front, 0.226 rear).
FALLBACK_SCALES = (1.0, 0.9, 0.8)
SHRINK_COST = 0.05
MIN_WIDTH = 0.23
BADGE_BAND = 0.4  # a run of badge-technique cells this wide is grille artwork (m)
MIX_COST = 0.1
LOD_PUSH_LIMIT = 0.08  # coarser LODs move the plate out by at most this
# Baked AO bytes for the plate vertices (forza2dsf.vertex_sky): an open,
# vertical face, sky term ~0.48 against vanilla plates' ~0.5.
PLATE_AO = (95, 96, 97, 96)
SURFACE_CLASSES = (1, 2)  # paint, trim (depth-map classes below)
# Aspect ratio (width / slant_height) separating US (12x6 in = 2.00:1) and EU
# (520x110 mm = 4.73:1) FH4 stock Plate base slabs. Confirmed-static across all 707
# cars / 709 draws: US slabs span 1.944..2.034 and EU slabs span 4.095..5.165,
# with an empty gap from 2.034 to 4.095 (midpoint 3.0; research/plates.md).
EU_PLATE_ASPECT = 3.0
# Sub-millimetre half-plate deflection threshold below which a locator slab is flat
# (flat FH4 slabs measure bend <= 0.002 -> < 0.3 mm across half a US plate).
LOCATOR_FLAT_DEFLECTION = 0.001


# --- the host's plates ------------------------------------------------------------------


@dataclass
class HostPlate:
    end: str  # "front" / "rear"
    centre: tuple[float, float, float]
    size: tuple[float, float]  # width (x), height (y)
    pair: tuple[int, int]  # s9 bytes 0, 1 (panel)
    triangles: int
    tilt: float = 0.0  # dd/dy seen from the end (+: faces up; area-weighted normal)


@dataclass
class HostPlates:
    plates: dict  # end -> HostPlate
    body_y: tuple[float, float]  # host part-0 vertex y range (body box)


def _vb_col_view(vb, element, n_comp: int) -> np.ndarray:
    from dsfforza.formats import vehicle_mesh as vm

    vm._init_np_types()
    dt = vm._NP_TYPES[element.type]
    return np.ndarray(
        (vb.count, n_comp), dtype=dt, buffer=vb.data, offset=element.offset, strides=(vb.stride, dt.itemsize)
    )


def standard_plates(ends: tuple[str, ...] = ("rear", "front")) -> HostPlates:
    """Donor-free DSF San Francisco plate specification from all 150 vanilla vehicles
    (research/host-free-mesh.md, Part A): vanilla fleet median front/rear plate sizes
    and body-box relative heights, with zero reads from any donor MODL."""
    plates = {}
    for end in ends:
        if end not in STANDARD_PLATE_SIZE:
            raise ValueError(f"unknown plate end {end!r}")
        z = 1.0 if end == "front" else -1.0
        plates[end] = HostPlate(
            end=end,
            centre=(0.0, STANDARD_PLATE_REL_Y[end], z),
            size=STANDARD_PLATE_SIZE[end],
            pair=(0, 0),
            triangles=2,
            tilt=0.0,
        )
    return HostPlates(plates=plates, body_y=(0.0, 1.0))


def host_plates(stream, vehc, *, fallback_standard: bool = False) -> HostPlates:
    """Plates of a vanilla vehicle's full entry (MODL part 0, mask 4): triangles on
    a shared-atlas material whose UV0 centroid is on the plate. When `fallback_standard`
    is True, any end missing from the donor host is filled from `standard_plates()`."""
    from dsfforza.convert.damage import load_mesh
    from dsfforza.formats import vehicle_mesh as vm

    mesh = load_mesh(stream, vehc)
    u0, v0, u1, v1 = PLATE_UV
    ends: dict[str, list] = {}
    y_min = math.inf
    y_max = -math.inf
    for lod in mesh.parts[0].lods if mesh.parts else []:
        if lod.mask != 4:
            continue
        for n in lod.submodels:
            sub = mesh.submodels[n]
            n_tris = sub.index_count // 3
            if not n_tris:
                continue
            vb = mesh.vertex_buffers[sub.vertex_buffer]
            ib = mesh.index_buffers[sub.index_buffer]
            tri_idx = (
                np.frombuffer(ib, dtype="<u2", count=n_tris * 3, offset=sub.first_index * 2)
                .astype(np.int64)
                .reshape(n_tris, 3)
                + sub.base_vertex
            )
            pos_v = _vb_col_view(vb, vb.elements[0], 3)
            used_y = pos_v[tri_idx, 1]
            y_lo = float(used_y.min()) * vm.POSITION_SCALE
            y_hi = float(used_y.max()) * vm.POSITION_SCALE
            y_min = min(y_min, y_lo)
            y_max = max(y_max, y_hi)
            if sub.material not in SHARED_ATLAS_MATERIALS:
                continue
            e8 = vb.element(8)
            uv_f = _vb_col_view(vb, e8, 2).astype(np.float64)
            t_uv = uv_f[tri_idx]
            cu = (t_uv[:, 0, 0] + t_uv[:, 1, 0] + t_uv[:, 2, 0]) / 3.0
            cv = (t_uv[:, 0, 1] + t_uv[:, 1, 1] + t_uv[:, 2, 1]) / 3.0
            # Exact plate face rect in shared atlas 00122b73d1fa1227 (texels 505..613 x 454..510);
            # a margin outside u0 bleeds into the dark seam at x=500 (vanilla 189 front fenders).
            hits = np.flatnonzero((cu >= u0) & (cu <= u1) & (cv >= v0) & (cv <= v1))
            if not len(hits):
                continue
            e9 = vb.element(9)
            for ti in hits.tolist():
                a, b, c_i = int(tri_idx[ti, 0]), int(tri_idx[ti, 1]), int(tri_idx[ti, 2])
                pts = [vm.position(vb, a), vm.position(vb, b), vm.position(vb, c_i)]
                s9 = tuple(vb.read(e9, a)[:2]) if e9 is not None else (0, 0)
                cz = (pts[0][2] + pts[1][2] + pts[2][2]) / 3.0
                ends.setdefault("front" if cz > 0 else "rear", []).append((pts, s9))
    plates = {}
    for end, tris in ends.items():
        pts = [p for t, _ in tris for p in t]
        lo = [min(p[a] for p in pts) for a in range(3)]
        hi = [max(p[a] for p in pts) for a in range(3)]
        pair = Counter(s9 for _, s9 in tris).most_common(1)[0][0]
        # Normals turned out of the end (either winding), summed by area.
        out = 1.0 if end == "front" else -1.0
        normal = np.zeros(3)
        for t, _ in tris:
            a, b, c = (np.array(p) for p in t)
            n = np.cross(b - a, c - a)
            normal += n if n[2] * out >= 0 else -n
        tilt = float(normal[1] / abs(normal[2])) if abs(normal[2]) > 1e-12 else 0.0
        plates[end] = HostPlate(
            end, tuple((lo[a] + hi[a]) / 2 for a in range(3)), (hi[0] - lo[0], hi[1] - lo[1]), pair, len(tris), tilt
        )
    body_y = (y_min, y_max) if math.isfinite(y_min) else (0.0, 1.0)
    if fallback_standard:
        hy0, hy1 = body_y
        hspan = max(1e-6, hy1 - hy0)
        std = standard_plates()
        for end, sp in std.plates.items():
            if end not in plates:
                plates[end] = dataclasses.replace(sp, centre=(0.0, hy0 + sp.centre[1] * hspan, sp.centre[2]))
    return HostPlates(plates, body_y)


# --- depth maps of the Forza body ---------------------------------------------------------

CLASS = {"paint": 1, "trim": 2, "chrome": 2, "glass": 3, "textured": 4, "tyre": 5}
# What a plate must not hide (depth map `feat`): badges and emblems, lamps, exhaust
# sections (the Zonda Cinque's centre tailpipes, the Furai's centre exhaust), and
# aerodynamic wing/spoiler sections (905 Evo, R8 LMP, R18, Speed 8, Sauber C9; #277).
# Grilles are marked too: a plate may cross one (on a bracket, as on the real cars)
# but a grille is no mounting face.
FEAT_GRILLE, FEAT_BADGE, FEAT_LAMP, FEAT_EXHAUST, FEAT_WING = 1, 2, 3, 4, 5
FLAT_TRIM_ART = ("dsf_trim_gloss", "dsf_trim_grey")  # trim_art's one-colour trims


def feature(technique: str) -> int:
    """FEAT_* of a Forza technique (trim_art's names by their source technique)."""
    from dsfforza.convert import forza_materials as fm

    n = fm.technique_source(technique).lower()
    if "badge" in n or "emblem" in n:
        return FEAT_BADGE
    if n.startswith("grille"):
        return FEAT_GRILLE
    role, family = fm.classify(technique)
    if family == fm.LIGHTS and role in (fm.TEXTURED, fm.GLASS):
        return FEAT_LAMP
    return 0


def body_triangles(sections, lod: int, place) -> list:
    """(DSF points, class, section name, feature) for every body triangle at `lod`."""
    from dsfforza.convert import forza_materials as fm

    out = []
    for s in sections:
        for sub in s.subsections:
            if sub.lod != lod or sub.material in FORZA_PLATE_TECHNIQUES or sub.material == PLATE_TECHNIQUE:
                continue
            role, _ = fm.classify(sub.material)
            if role == fm.SKIP:
                continue
            # trim_art's flat-colour trims (dsf_trim_gloss~misc, dsf_trim_grey~...) are
            # the Forza trim they came from: mounting faces (the Mazda 2's rear
            # bumper recess, gloss trim, would be no face, and its plate would fall
            # back onto the boot lid). Detail trims are grille bars and the like (the
            # Challenger SRT8's upper grille): no face, but no badge either.
            c, f = CLASS.get(role, 0), feature(sub.material)
            kind = fm.technique_scale(sub.material)[0]
            if kind in FLAT_TRIM_ART:
                c = CLASS.get(fm.classify(fm.technique_source(sub.material))[0], 0)
            elif kind == "dsf_trim_detail":
                f = FEAT_GRILLE
            if s.name.lower().startswith("exhaust"):
                f = FEAT_EXHAUST
            elif s.name.lower().startswith(("wing", "spoiler")) and f != FEAT_LAMP:
                f = FEAT_WING
            pool = s.vertices_for(sub)
            for t in sub.triangles():
                out.append(([place.point(pool[i].position) for i in t], c, s.name, f))
    return out


@dataclass
class DepthMap:
    """Nearest body surface seen from one end, on a grid. Column j is the
    viewer's right coordinate s = s0 + (j + 0.5) PX (rear: s = -x, front: s = x);
    row i is y = y1 - (i + 0.5) PX; depth d = z at the rear, -z at the front
    (smaller is nearer the viewer)."""

    end: str
    s0: float
    y1: float
    depth: np.ndarray
    cls: np.ndarray
    sec: np.ndarray
    names: list
    feat: np.ndarray  # FEAT_* of the nearest surface (0: none)

    def col(self, s: float) -> float:
        return (s - self.s0) / PX - 0.5

    def row(self, y: float) -> float:
        return (self.y1 - y) / PX - 0.5

    def s_of(self, j) -> np.ndarray:
        return self.s0 + (np.asarray(j) + 0.5) * PX

    def y_of(self, i) -> np.ndarray:
        return self.y1 - (np.asarray(i) + 0.5) * PX


def view_coords(end: str, p) -> tuple[float, float, float]:
    """(s, y, d) of a DSF point seen from `end`."""
    return (-p[0], p[1], p[2]) if end == "rear" else (p[0], p[1], -p[2])


DEPTH_CHUNK = 1 << 18  # fragments (triangle x box cell) rasterised at once


def _body_triangles_arrays(sections, lod: int, place):
    """Vectorized body_triangles returning (corners (N,3,3), cls (N,) int8, names list[str], feat (N,) int8)."""
    from dsfforza.convert import forza_materials as fm
    from dsfforza.formats.carbin import pool_arrays, sub_tri_array

    c_parts, cls_parts, feat_parts, name_list = [], [], [], []
    dy, dz = place.dy, place.dz
    for s in sections:
        for sub in s.subsections:
            if sub.lod != lod or sub.material in FORZA_PLATE_TECHNIQUES or sub.material == PLATE_TECHNIQUE:
                continue
            role, _ = fm.classify(sub.material)
            if role == fm.SKIP:
                continue
            c, f = CLASS.get(role, 0), feature(sub.material)
            kind = fm.technique_scale(sub.material)[0]
            if kind in FLAT_TRIM_ART:
                c = CLASS.get(fm.classify(fm.technique_source(sub.material))[0], 0)
            elif kind == "dsf_trim_detail":
                f = FEAT_GRILLE
            if s.name.lower().startswith("exhaust"):
                f = FEAT_EXHAUST
            elif s.name.lower().startswith(("wing", "spoiler")) and f != FEAT_LAMP:
                f = FEAT_WING
            t_arr = sub_tri_array(sub)
            if not len(t_arr):
                continue
            pos_arr = pool_arrays(s.vertices_for(sub))[0]
            pts = pos_arr[t_arr]
            dsf = np.empty_like(pts)
            dsf[:, :, 0] = -pts[:, :, 0]
            dsf[:, :, 1] = pts[:, :, 1] + dy
            dsf[:, :, 2] = -pts[:, :, 2] + dz
            nt = len(t_arr)
            c_parts.append(dsf)
            cls_parts.append(np.full(nt, c, dtype=np.int8))
            feat_parts.append(np.full(nt, f, dtype=np.int8))
            name_list.extend([s.name] * nt)
    if not c_parts:
        return (
            np.empty((0, 3, 3), dtype=np.float64),
            np.empty(0, dtype=np.int8),
            [],
            np.empty(0, dtype=np.int8),
        )
    return (
        c_parts[0] if len(c_parts) == 1 else np.concatenate(c_parts, axis=0),
        cls_parts[0] if len(cls_parts) == 1 else np.concatenate(cls_parts, axis=0),
        name_list,
        feat_parts[0] if len(feat_parts) == 1 else np.concatenate(feat_parts, axis=0),
    )


def _body_tris_slice(pack, mask_or_idx):
    corners, tri_cls, tri_names, tri_feat = pack
    if isinstance(mask_or_idx, np.ndarray) and mask_or_idx.dtype == np.bool_:
        idx = np.flatnonzero(mask_or_idx)
    else:
        idx = mask_or_idx
    return (
        corners[idx],
        tri_cls[idx],
        [tri_names[i] for i in idx.tolist()] if isinstance(idx, np.ndarray) else [tri_names[i] for i in idx],
        tri_feat[idx],
    )


def depth_map(tris, end: str, s_range, y_range) -> DepthMap:
    """The body seen from `end` on PX cells over s_range x y_range: per cell the
    nearest triangle covering its centre, the earliest of equals (a z-buffer of
    the triangles in order with a strict `<`). All triangles' box cells are
    tested at once, DEPTH_CHUNK fragments at a time, with the loop's float
    operations; `names` lists sections in the order their first triangle that
    won a cell came."""
    s0, s1 = s_range
    y0, y1 = y_range
    width, height = max(1, int(round((s1 - s0) / PX))), max(1, int(round((y1 - y0) / PX)))
    depth = np.full(height * width, np.inf)
    cls = np.zeros(height * width, np.int8)
    sec = np.full(height * width, -1, np.int32)
    feat = np.zeros(height * width, np.int8)
    names: list = []
    index: dict = {}
    is_pack = isinstance(tris, tuple) and len(tris) == 4 and isinstance(tris[0], np.ndarray)
    n_tris = len(tris[0]) if is_pack else len(tris)
    if n_tris:
        if is_pack:
            corners, tri_cls, tri_names, tri_feat = tris
            v = np.empty_like(corners)
            if end == "rear":
                v[:, :, 0] = -corners[:, :, 0]
                v[:, :, 1] = corners[:, :, 1]
                v[:, :, 2] = corners[:, :, 2]
            else:
                v[:, :, 0] = corners[:, :, 0]
                v[:, :, 1] = corners[:, :, 1]
                v[:, :, 2] = -corners[:, :, 2]
        else:
            v = np.array([[view_coords(end, p) for p in pts] for pts, *_ in tris], float).reshape(-1, 3, 3)
            tri_cls = np.array([t[1] for t in tris], dtype=np.int8)
            tri_feat = np.array([t[3] for t in tris], dtype=np.int8)
            tri_names = [t[2] for t in tris]
        from dsfforza import _accel

        wrote = _accel.plates_depth_map(v, tri_cls, tri_feat, s0, y1, PX, width, height, depth, cls, feat, sec)
        if wrote is not None:
            for i in np.flatnonzero(wrote).tolist():
                name = tri_names[i]
                if name not in index:
                    index[name] = len(names)
                    names.append(name)
            won = sec >= 0
            tri_name = np.full(n_tris, -1, np.int32)
            for i in np.unique(sec[won]).tolist():
                tri_name[i] = index[tri_names[i]]
            sec[won] = tri_name[sec[won]]
        else:
            _depth_map_py(tri_names, v, tri_cls, tri_feat, s0, y1, width, height, depth, cls, feat, sec, names, index)
    shape = (height, width)
    return DepthMap(
        end, s0, y1, depth.reshape(shape), cls.reshape(shape), sec.reshape(shape), names, feat.reshape(shape)
    )


def _depth_map_py(tri_names, v, tri_cls, tri_feat, s0, y1, width, height, depth, cls, feat, sec, names, index):
    q = (v[:, :, 0] - s0) / PX
    r = (y1 - v[:, :, 1]) / PX
    area = (q[:, 1] - q[:, 0]) * (r[:, 2] - r[:, 0]) - (r[:, 1] - r[:, 0]) * (q[:, 2] - q[:, 0])
    cx0 = np.maximum(np.trunc(q.min(1)), 0)
    cx1 = np.minimum(np.trunc(q.max(1)) + 1, width)
    cy0 = np.maximum(np.trunc(r.min(1)), 0)
    cy1 = np.minimum(np.trunc(r.max(1)) + 1, height)
    live = np.flatnonzero(~(np.abs(area) < 1e-9) & (cx0 < cx1) & (cy0 < cy1))
    bw = (cx1 - cx0)[live].astype(np.int64)
    count = bw * (cy1 - cy0)[live].astype(np.int64)
    q0 = np.ascontiguousarray(q[:, 0])
    q1 = np.ascontiguousarray(q[:, 1])
    q2 = np.ascontiguousarray(q[:, 2])
    r0 = np.ascontiguousarray(r[:, 0])
    r1 = np.ascontiguousarray(r[:, 1])
    r2 = np.ascontiguousarray(r[:, 2])
    v0z = np.ascontiguousarray(v[:, 0, 2])
    v1z = np.ascontiguousarray(v[:, 1, 2])
    v2z = np.ascontiguousarray(v[:, 2, 2])
    cx0_i = cx0.astype(np.int32)
    cy0_i = cy0.astype(np.int32)
    bw_i = bw.astype(np.int32)
    writes = []
    ends = np.cumsum(count)
    start = 0
    while start < len(live):
        stop = int(np.searchsorted(ends, (ends[start - 1] if start else 0) + DEPTH_CHUNK, "right"))
        stop = max(stop, start + 1)
        cnt_s = count[start:stop]
        cnt_p = cnt_s.astype(np.intp, copy=False)
        t = np.repeat(live[start:stop], cnt_p)
        cnt32 = cnt_s.astype(np.int32)
        k = np.arange(len(t), dtype=np.int32) - np.repeat(np.cumsum(cnt32) - cnt32, cnt32)
        dy_k, dx_k = np.divmod(k, np.repeat(bw_i[start:stop], cnt_p))
        px = cx0_i[t] + dx_k
        py = cy0_i[t] + dy_k
        xs, ys = px + 0.5, py + 0.5
        at = area[t]
        w0 = ((q1[t] - xs) * (r2[t] - ys) - (r1[t] - ys) * (q2[t] - xs)) / at
        w1 = ((q2[t] - xs) * (r0[t] - ys) - (r2[t] - ys) * (q0[t] - xs)) / at
        w2 = 1.0 - w0 - w1
        in_tri = np.flatnonzero((w0 >= -1e-6) & (w1 >= -1e-6) & (w2 >= -1e-6))
        start = stop
        if not len(in_tri):
            continue
        ti = t[in_tri]
        d = w0[in_tri] * v0z[ti] + w1[in_tri] * v1z[ti] + w2[in_tri] * v2z[ti]
        cell = (py[in_tri].astype(np.int64) * width) + px[in_tri].astype(np.int64)
        ok = d < depth[cell]
        if not ok.any():
            continue
        t, d, cell = ti[ok], d[ok], cell[ok]
        # Which triangles wrote a cell when their turn came: nearer than the
        # cell's depth before this chunk and than every earlier fragment of it.
        order = np.lexsort((t, cell))
        ts, ds, cs = t[order], d[order], cell[order]
        rank = np.unique(ds, return_inverse=True)[1].astype(np.int64)
        group = np.cumsum(np.r_[True, cs[1:] != cs[:-1]], dtype=np.int64)
        key = (group[-1] + 1 - group) * (int(rank.max()) + 1) + rank
        before = np.r_[np.iinfo(np.int64).max, np.minimum.accumulate(key)[:-1]]
        writes.append(np.unique(ts[key < before]))
        # Each cell's final fragment of this chunk: the nearest, the earliest of equals.
        order = np.lexsort((t, d, cell))
        cs = cell[order]
        first = order[np.r_[True, cs[1:] != cs[:-1]]]
        depth[cell[first]] = d[first]
        cls[cell[first]] = tri_cls[t[first]]
        feat[cell[first]] = tri_feat[t[first]]
        sec[cell[first]] = -2 - t[first]  # the triangle for now, its name's index below
    for i in np.unique(np.concatenate(writes)).tolist() if writes else ():
        name = tri_names[i]
        if name not in index:
            index[name] = len(names)
            names.append(name)
    won = sec <= -2
    tri_name = np.full(len(tri_names), -1, np.int32)
    for i in np.unique(-2 - sec[won]).tolist():
        tri_name[i] = index[tri_names[i]]
    sec[won] = tri_name[-2 - sec[won]]


def fit_plane(dm: DepthMap, rows: slice, cols: slice, mask=None):
    """d = b * y + c over the finite cells (no slope across: plates stay square
    to the car). Returns (b, c, rms, residuals) or None."""
    win = dm.depth[rows, cols]
    ok = np.isfinite(win) if mask is None else (np.isfinite(win) & mask)
    if ok.sum() < 6:
        return None
    ii, _ = np.nonzero(ok)
    y = dm.y_of(ii + rows.start)
    a = np.c_[y, np.ones(len(y))]
    (b, c), *_ = np.linalg.lstsq(a, win[ok], rcond=None)
    res = win[ok] - (b * y + c)
    return float(b), float(c), float(math.sqrt(float((res**2).mean()))), res


# --- Forza's plate pocket -----------------------------------------------------------------
# Forza draws no plate on most cars, but their bodies are modelled with the real car's
# plate pocket: a recess with walls on both sides and above or below it, about plate
# size, on the centre line (the E46 M3's in its boot lid, 0.55 x 0.18 m; the Focus
# RS500's in its tailgate; the Joss JT1's in its lower bumper). The window search
# (plan_end) scores a host-plate-sized window by its border ring, which can't tell a
# pocket wider than the host's plate (walls on one side of the ring) from a crease in
# a bumper, so the host's plate height chose between them (research/plates.md, #408).
# Here the pocket is measured itself: rays from the centre line out to its walls.
POCKET_RISE = 3  # cells: a wall comes RECESS_STEP nearer within this many
POCKET_GAP = 0.02  # a cell this much farther than the last: a gap (shut line, panel edge)
POCKET_WALL = 8  # cells beyond a wall's foot searched for its top
POCKET_REACH = (0.45, 0.3)  # rays across and up / down (m)
# The smallest plate a pocket must hold: vanilla's smallest rear plate, 0.226 x 0.101 m
# (vanilla 199; host_plates over the 140 vanilla rear plates). Rays stop at the first
# wall cell, so a pocket measured n cells across is n + 1 between its walls' feet on
# average (half a cell at each wall): it holds the plate from one cell under its size.
# The C5R's lower valance slot and the Chevelle's bumper slot (0.08 m) hold none; the
# Skyline R32's bumper pad (0.40 x 0.10) does.
# Physical ground-clearance envelope across all 150 vanilla DSF vehicles (272 plates,
# research/plates.md, #878): lowest plate bottom +0.1186 m (sid 142 Rally 01 front;
# rear min +0.2709 m sid 156 Pick Up 06), highest plate top +1.5514 m (sid 167 Bus 02
# front; rear max +1.3055 m sid 290).
VANILLA_PLATE_GROUND = (0.1186, 1.5514)
VANILLA_MIN_PLATE = (0.226, 0.101)
POCKET_WIDTH = (VANILLA_MIN_PLATE[0] - PX, 0.80)
POCKET_HEIGHT = (VANILLA_MIN_PLATE[1] - PX, 0.32)
# A centred plate pocket must keep a plate of vanilla's smallest rear width
# (VANILLA_MIN_PLATE[0] = 0.226 m) straddling x = 0: |centre_s| <= 0.113 m. Across all
# 150 vanilla vehicles, centred plates sit at |x| <= 0.0145 m vs side-mounted plates at
# >= 0.3145 m; across all 721 Forza cars (555 usable rear pockets), max |s| is 0.0750 m
# (GMC_YukonXL_01, forza-mesh; max pocket-placed 0.0453 m on SHE_Cobra427_65; 0 above).
POCKET_OFF_CENTRE = VANILLA_MIN_PLATE[0] / 2
POCKET_MERGE = 0.03  # seeds whose pockets agree within this are one pocket
# Rear plates only: at the front the closed openings are air intakes and grilles whose
# mesh is texture, not geometry (the RSX's and F40's lower intakes, the 135i's kidneys,
# the Focus ST's lower grille), which depth alone can't tell from a plate pocket.
POCKET_ENDS = ("rear",)
# The plate clear of the pocket's walls across and up / down (m): the margins the window
# search leaves round the face it found (room_w, room_h).
POCKET_ROOM = (0.02, 0.015)
# Side walls coming out further than this: a diffuser channel or an exhaust surround
# (the M3 GTR race car's 1.4 m, the ARX-02a's 0.36, the Corvette Z06's 0.21), not a
# plate pocket (bumper pockets' run to about 0.1: the Syclone's, the Chevelle's).
POCKET_DEEP = 0.2
# A plate lamp this near a pocket lights it (across, up / down). Measured across all 66
# rear numplate-lamp cars (721-car roster): all 48 production lamp-lit usable pockets
# across 47 cars (BMW_1M_11 has two) sit at dx <= 0.0126 m (PON_FirebirdTransAm_77 side
# lamps; 46 other cars 0.000 m) and dy <= 0.0122 m (0.0270 m including relaxed wide
# AST_DB5Vantage_64 at w = 0.86 m), while unlit usable pockets sit at dy >= 0.0754 m and
# unrelated horizontal offset is dx = 0.0376 m; (0.025, 0.05) is the midpoint of those
# empty gaps.
LAMP_REACH = (0.025, 0.05)
# Minimum area-weighted normal bias of Forza's numplate emitter triangles to read their
# shining direction (down, up, or inward from flanking side lamps). Across all 64 rear
# numplate cars (721-car roster): 53 downward cars have ny in [-1.000, -0.300]
# (inw <= 0.047), 4 upward cars (BMW_2002Turbo_73, FER_250GT_60, LAN_DeltaS4_86,
# NIS_Skyline2000GTR_71) have ny in [+0.350, +0.995] (inw <= 0.007), 4 inward side-lamp
# cars (EAE_Speedster_12, JAG_Etype_61, PON_FirebirdTransAm_77, RUF_Yellowbird_87) have
# inw in [+0.543, +0.989] (|ny| <= 0.060), and 3 closed 3D housings cancel to
# max(inw, |ny|) <= 0.064; 0.2 is the midpoint of the empty 0.064..0.350 gap (#446).
LAMP_AIM_MIN = 0.2
# A pocket whose best in-pocket plate still covers more than this share of an emblem or
# lamp is an emblem/grille recess, not a plate pocket. Across all 465 rear-pocket cars
# (721-car roster, exact inside-plate cells): 457 cover 0.0%, 6 real pockets sit at
# 0.37%..6.06% (keyholes/bezels: BMW_M5_12 0.37%, BMW_M635CSi_84 0.64%, MER_300SEL_72
# 2.80%, CHE_CorvetteZR1_70 4.17%, FOR_Pinto_71 6.06%), and the 2 emblem-blocked
# non-pockets sit at 13.29% (FER_FXX_05) and 21.21% (BMW_Z4GT3_10); 0.10 sits at the
# midpoint of the empty 6.1%..13.3% gap (#446).
POCKET_EMBLEM_DROP = 0.10


@dataclass
class Pocket:
    centre: tuple[float, float]  # (s, y)
    size: tuple[float, float]  # between its walls
    bounds: tuple[str, str, str, str]  # left, right, up, down: wall / gap
    tilt: float
    paint: float  # share of its floor on paint
    walls: tuple[float, float, float, float]  # how far each wall comes out (m; 0: a gap)
    seeds: int = 1

    def report(self) -> dict:
        return {
            "centre_s_y": [round(c, 3) for c in self.centre],
            "size": [round(c, 3) for c in self.size],
            "bounds": list(self.bounds),
            "walls": [round(w, 3) for w in self.walls],
            "paint": round(self.paint, 2),
            "seeds": self.seeds,
        }


def pocket_ray(dm: DepthMap, start: tuple[int, int], step: tuple[int, int], limit: int, tilt: float):
    """(cells, kind, rise) from `start` along `step` to the first boundary: "wall" (the
    surface comes RECESS_STEP nearer within POCKET_RISE cells, the plane of `tilt`
    taken off; rise: how much nearer its top is, within POCKET_WALL cells), "gap" (a
    hole, or a cell POCKET_GAP farther than the last), "stop" (a lamp, glass, grille or
    exhaust: no pocket wall) or "open" (none within `limit`). Badges are seen past;
    varying-texel trims (`dsf_trim_art`, cls=textured, feat=0) keep their true geometry
    so 3D diffuser/bumper walls and gaps still bound the pocket (LAM_Gallardo_05,
    HON_NSXR_05, TES_RoadsterS_11, fer_f142_10; #527)."""
    height, width = dm.depth.shape
    i0, j0 = start
    y0 = float(dm.y_of(i0))

    def residual(k):
        i, j = i0 + step[0] * k, j0 + step[1] * k
        if not (0 <= i < height and 0 <= j < width):
            return None, 0, 0
        return float(dm.depth[i, j]) - tilt * (float(dm.y_of(i)) - y0), int(dm.feat[i, j]), int(dm.cls[i, j])

    floor = [float(dm.depth[i0, j0])]
    for k in range(1, limit + 1):
        r, feat, cls = residual(k)
        if r is None:
            return k, "open", 0.0
        if feat == FEAT_BADGE:
            floor.append(floor[-1])
            continue
        if feat in (FEAT_LAMP, FEAT_GRILLE, FEAT_EXHAUST) or cls == CLASS["glass"]:
            return k, "stop", 0.0
        if not math.isfinite(r) or r - floor[-1] > POCKET_GAP:
            return k, "gap", 0.0
        base = max(floor[-POCKET_RISE:])
        if r < base - RECESS_STEP:
            top = r
            for n in range(k + 1, k + POCKET_WALL + 1):
                q = residual(n)[0]
                if q is None or not math.isfinite(q) or q - top > POCKET_GAP:
                    break
                top = min(top, q)
            return k, "wall", base - top
        floor.append(r)
    return limit + 1, "open", 0.0


def pockets(dm: DepthMap, ground: float, face_down: float = FACE_DOWN) -> list[Pocket]:
    """Plate pockets of an end: from each paint or trim cell on the centre line, rays
    left, right, up and down; a pocket has walls left and right and a wall above or
    below it (the other side may be a gap: the boot lid's edge under the E46 M3's),
    is POCKET_WIDTH x POCKET_HEIGHT and centred within POCKET_OFF_CENTRE, and its
    floor faces out within the recess search's tilts. Seeds of one pocket merge."""
    height = dm.depth.shape[0]
    j0 = int(round(dm.col(0.0)))
    reach_s, reach_y = (int(round(r / PX)) for r in POCKET_REACH)
    seeds: list = []  # (pocket, top row, bottom row)
    for i in range(2, height - 2):
        y = float(dm.y_of(i))
        if not VANILLA_PLATE_GROUND[0] <= y - ground <= VANILLA_PLATE_GROUND[1]:
            continue
        if dm.cls[i, j0] not in SURFACE_CLASSES or dm.feat[i, j0] in (FEAT_LAMP, FEAT_GRILLE, FEAT_EXHAUST):
            continue
        column = dm.depth[i - 2 : i + 3, j0]
        if not np.isfinite(column).all() or float(np.abs(np.diff(column)).max()) > RECESS_STEP:
            continue  # on a wall or an edge, not a floor
        tilt = float(np.polyfit(dm.y_of(np.arange(i - 2, i + 3)), column, 1)[0])
        if not -face_down <= tilt <= MAX_TILT:
            continue
        kl, left, rl = pocket_ray(dm, (i, j0), (0, -1), reach_s, 0.0)
        kr, right, rr = pocket_ray(dm, (i, j0), (0, 1), reach_s, 0.0)
        if left != "wall" or right != "wall":
            continue
        ku, up, ru = pocket_ray(dm, (i, j0), (-1, 0), reach_y, tilt)
        kd, down, rd = pocket_ray(dm, (i, j0), (1, 0), reach_y, tilt)
        if not ({up, down} <= {"wall", "gap"} and "wall" in (up, down)):
            continue
        size = ((kl + kr - 1) * PX, (ku + kd - 1) * PX)
        centre = (float(dm.s_of(j0 + (kr - kl) / 2)), float(dm.y_of(i + (kd - ku) / 2)))
        if not (POCKET_WIDTH[0] <= size[0] <= POCKET_WIDTH[1] and POCKET_HEIGHT[0] <= size[1] <= POCKET_HEIGHT[1]):
            continue
        if abs(centre[0]) > POCKET_OFF_CENTRE:
            continue
        if (
            centre[1] - VANILLA_MIN_PLATE[1] / 2 - ground < VANILLA_PLATE_GROUND[0]
            or centre[1] + VANILLA_MIN_PLATE[1] / 2 - ground > VANILLA_PLATE_GROUND[1]
        ):
            continue
        inside = dm.cls[i - ku + 1 : i + kd, j0 - kl + 1 : j0 + kr]
        pocket = Pocket(
            centre, size, (left, right, up, down), tilt, float(np.mean(inside == CLASS["paint"])), (rl, rr, ru, rd)
        )
        seeds.append((pocket, i - ku, i + kd))
    # Seeds whose rays end on the same walls above and below are one pocket; its width
    # is their median (rays near a rounded corner or a sloping side wall stop short).
    groups: list[list] = []
    for seed in seeds:
        for g in groups:
            if abs(g[0][1] - seed[1]) * PX < POCKET_MERGE and abs(g[0][2] - seed[2]) * PX < POCKET_MERGE:
                g.append(seed)
                break
        else:
            groups.append([seed])
    found = []
    for g in groups:
        middle = sorted(g, key=lambda k: k[0].size[0])[len(g) // 2][0]
        found.append(dataclasses.replace(middle, seeds=len(g)))
    return found


def _plate_cells(dm: DepthMap, centre: tuple[float, float], size: tuple[float, float]) -> tuple[slice, slice]:
    """Depth-map slices of cells whose centres lie inside the plate rectangle."""
    (s, y), (w, h) = centre, size
    height, width = dm.depth.shape
    r0 = max(0, math.ceil(dm.row(y + h / 2)))
    r1 = min(height, math.floor(dm.row(y - h / 2)) + 1)
    c0 = max(0, math.ceil(dm.col(s - w / 2)))
    c1 = min(width, math.floor(dm.col(s + w / 2)) + 1)
    return slice(r0, max(r0, r1)), slice(c0, max(c0, c1))


def _pocket_hidden(dm: DepthMap) -> np.ndarray:
    badge = dm.feat == FEAT_BADGE
    return (badge & (run_widths(badge) * PX < BADGE_BAND)) | (dm.feat == FEAT_LAMP)


def _slide_in_pocket(
    dm: DepthMap, pocket: Pocket, size: tuple[float, float], hidden: np.ndarray
) -> tuple[float, float, float]:
    """(s, y, hidden_share) for a plate of `size` slid vertically inside `pocket`."""
    (s, y), (_, h) = pocket.centre, size
    free = max(0.0, (pocket.size[1] - POCKET_ROOM[1] - h) / 2)
    best = None
    for dy in np.arange(-free, free + 1e-9, PX) if free > 0 else (0.0,):
        cy = y + float(dy)
        rows, cols = _plate_cells(dm, (s, cy), size)
        hid = float(hidden[rows, cols].mean()) if rows.stop > rows.start and cols.stop > cols.start else 0.0
        key = (round(hid, 3), abs(float(dy)))
        if best is None or key < best[0]:
            best = (key, cy, hid)
    return s, best[1], best[2]


def place_in_pocket(dm: DepthMap, pocket: Pocket, size: tuple[float, float]) -> tuple[float, float]:
    """(s, y) of the plate in its pocket: centred, or moved up or down within the
    pocket's room to the height that covers the least of an emblem or lamp in it (the
    ix20's tailgate pocket holds its badge above the plate's place, the CLK55's its
    third brake lamp's foot)."""
    s, cy, _ = _slide_in_pocket(dm, pocket, size, _pocket_hidden(dm))
    return s, cy


def _fit_in_pocket(
    dm: DepthMap, pocket: Pocket, base: tuple[float, float], hidden: np.ndarray
) -> tuple[tuple[float, float], tuple[float, float], float]:
    """Fit inside the measured walls, then optionally shrink to clear a badge or lamp.

    The window search's scale floor can exceed the available room here. Take
    the largest aspect-preserving plate that clears both pairs of walls.
    VANILLA_MIN_PLATE limits only the extra shrink for emblem clearance.
    """
    room = (pocket.size[0] - POCKET_ROOM[0], pocket.size[1] - POCKET_ROOM[1])
    k0 = _fit_scale(base, room)
    size0 = (base[0] * k0, base[1] * k0)
    s, cy0, hid0 = _slide_in_pocket(dm, pocket, size0, hidden)
    if hid0 == 0.0:
        return (s, cy0), size0, 0.0
    k_min = max(VANILLA_MIN_PLATE[0] / base[0], VANILLA_MIN_PLATE[1] / base[1])
    if k0 > k_min:
        scales = []
        k = k0 - 0.05
        while k > k_min + 1e-6:
            scales.append(k)
            k -= 0.05
        scales.append(k_min)
        for k in scales:
            cand_size = (base[0] * k, base[1] * k)
            cs, cy, hid = _slide_in_pocket(dm, pocket, cand_size, hidden)
            if hid == 0.0:
                return (cs, cy), cand_size, 0.0
    return (s, cy0), size0, hid0


def lamp_beside(pocket: Pocket, lamps) -> bool:
    """A plate lamp (numplate box) on or next to the pocket: in its walls or just
    outside them."""
    (s, y), (w, h) = pocket.centre, pocket.size
    return any(
        s1 >= s - w / 2 - LAMP_REACH[0]
        and s0 <= s + w / 2 + LAMP_REACH[0]
        and y1 >= y - h / 2 - LAMP_REACH[1]
        and y0 <= y + h / 2 + LAMP_REACH[1]
        for s0, s1, y0, y1 in lamps
    )


def usable_pockets(found: list[Pocket]) -> list[Pocket]:
    """Pockets whose side walls are no deeper than POCKET_DEEP."""
    return [p for p in found if max(p.walls[:2]) <= POCKET_DEEP]


def choose_pocket(found: list[Pocket], prior_y: float, lamps=()) -> Pocket | None:
    """The plate's pocket of `found` (usable_pockets): of those a plate lamp lights if
    any, the one seen from the most centre-line rows (a pocket's whole floor; a crease
    or a valance under a bumper is seen from a row or two: the Aston DBS's boot lid, 14
    rows, against the diffuser below it, 2), then the nearest the host's plate
    height."""
    if not found:
        return None
    lit = [p for p in found if lamp_beside(p, lamps)]
    # Roster-verified physical choice rule across all 721 cars (57 multi-pocket rears,
    # 57/57 on the real pocket; research/plates.md, #446, #527): p.seeds * PX is the
    # usable flat centre-line floor height (real pocket median 11 rows vs 2 for false
    # creases/valances; 2 ties broken cleanly by prior_y).
    return max(lit or found, key=lambda p: (p.seeds, -abs(p.centre[1] - prior_y)))


def plate_lamps(sections, end: str, place, z_mid: float, lod: int = 1) -> list[tuple[float, float, float, float]]:
    """Boxes (s0, s1, y0, y1) of Forza's plate lamps (technique numplate) at one end:
    the strips that light the plate, beside or above it."""
    from dsfforza.convert import forza_materials as fm

    out = []
    for s in sections:
        for sub in s.subsections:
            if sub.lod != lod or fm.technique_source(sub.material) != "numplate":
                continue
            pool = s.vertices_for(sub)
            pts = [place.point(pool[i].position) for t in sub.triangles() for i in t]
            if not pts or (sum(p[2] for p in pts) / len(pts) > z_mid) != (end == "front"):
                continue
            v = np.array([view_coords(end, p) for p in pts])
            out.append((float(v[:, 0].min()), float(v[:, 0].max()), float(v[:, 1].min()), float(v[:, 1].max())))
    return out


def lamp_aim(sections, end: str, place, z_mid: float, lod: int = 1) -> str:
    """Shining direction of Forza's plate lamps (technique numplate) at `end`, from
    their area-weighted vertex normals: 'down' (overhead strip), 'up' (bumper lamp
    shining up at the plate), 'inward' (flanking side lamps shining towards x = 0),
    or '' for closed 3D housings whose opposing faces cancel out (LAMP_AIM_MIN)."""
    from dsfforza.convert import forza_materials as fm
    from dsfforza.formats.carbin import pool_arrays, sub_tri_array

    sum_inw = sum_ny = sum_a = 0.0
    dy, dz = place.dy, place.dz
    rear = end == "rear"
    for s in sections:
        for sub in s.subsections:
            if sub.lod != lod or fm.technique_source(sub.material) != "numplate":
                continue
            t_arr = sub_tri_array(sub)
            if not len(t_arr):
                continue
            pos_arr, nrm_arr, *_ = pool_arrays(s.vertices_for(sub))
            pts = pos_arr[t_arr]
            dsf = np.empty_like(pts)
            dsf[:, :, 0] = -pts[:, :, 0]
            dsf[:, :, 1] = pts[:, :, 1] + dy
            dsf[:, :, 2] = -pts[:, :, 2] + dz
            if (float(dsf[:, :, 2].mean()) > z_mid) != (not rear):
                continue
            area = 0.5 * np.linalg.norm(np.cross(dsf[:, 1] - dsf[:, 0], dsf[:, 2] - dsf[:, 0]), axis=1)
            nrms = nrm_arr[t_arr].mean(axis=1)
            # Placement turns 180 deg about y: DSF normal = (-nx, ny, -nz).
            # In view_coords: rear s = -x_dsf = +x_forza (ns = +nx_forza),
            # front s = +x_dsf = -x_forza (ns = -nx_forza).
            s_c = -dsf[:, :, 0].mean(axis=1) if rear else dsf[:, :, 0].mean(axis=1)
            ns = nrms[:, 0] if rear else -nrms[:, 0]
            inw = np.where(s_c < -2 * PX, ns, np.where(s_c > 2 * PX, -ns, 0.0))
            sum_inw += float((inw * area).sum())
            sum_ny += float((nrms[:, 1] * area).sum())
            sum_a += float(area.sum())
    if sum_a <= 0.0:
        return ""
    inw_m, ny_m = sum_inw / sum_a, sum_ny / sum_a
    if max(inw_m, abs(ny_m)) < LAMP_AIM_MIN:
        return ""
    if inw_m >= abs(ny_m):
        return "inward"
    return "up" if ny_m > 0 else "down"


def lamp_height(lamps, plate_height: float, aim: str = "") -> float:
    """The plate's height by Forza's plate lamps: below an overhead strip ('down'),
    above a bumper-mounted upward lamp ('up'), or level with flanking side lamps
    ('inward'). Without normal bias (closed 3D housings), falls back to box aspect."""
    s0, s1, y0, y1 = max(lamps, key=lambda b: (b[1] - b[0]) * max(b[3] - b[2], PX))
    if aim == "inward" or (not aim and y1 - y0 > s1 - s0):
        return (y0 + y1) / 2
    if aim == "up":
        return y1 + plate_height / 2 + PX
    return y0 - plate_height / 2 - PX


# --- planning ----------------------------------------------------------------------------


@dataclass
class Plate:
    end: str
    centre: tuple[float, float]  # (s, y): viewer-right coordinate and height
    size: tuple[float, float]
    tilt: float  # dd/dy
    depth: float  # d at the centre (plate surface)
    source: str  # forza-mesh / forza-locator / pocket / recess / flat / host
    surface: str  # Forza section under the plate
    lod_depth: dict = field(default_factory=dict)  # lod -> plate d at the centre
    note: str = ""
    bend: float = 0.0  # dd/d|s - centre s|: each half turned back by this (0: flat)

    def point(self, ds: float, dy: float, lod: int | None = None):
        """DSF point of the plate at (ds, dy) from its centre (viewer's right, up)."""
        d0 = self.lod_depth.get(lod, self.depth) if lod is not None else self.depth
        s, y = self.centre
        d = d0 + self.tilt * dy + self.bend * abs(ds)
        return (-(s + ds), y + dy, d) if self.end == "rear" else (s + ds, y + dy, -d)

    def corners(self, lod: int | None = None):
        """DSF corners (viewer's top-left, top-right, bottom-right, bottom-left)."""
        w, h = self.size
        return [
            self.point(ds, dy, lod) for ds, dy in ((-w / 2, h / 2), (w / 2, h / 2), (w / 2, -h / 2), (-w / 2, -h / 2))
        ]

    def normal(self, side: int = 0) -> tuple[float, float, float]:
        """Outward DSF normal of the viewer's left (side -1) or right (+1) half, or
        along the centre line (0)."""
        a = self.bend * side
        n = math.sqrt(1 + self.tilt * self.tilt + a * a)
        if self.end == "rear":
            return (-a / n, self.tilt / n, -1.0 / n)
        return (a / n, self.tilt / n, 1.0 / n)

    def report(self) -> dict:
        return {
            "source": self.source,
            "surface": self.surface,
            "centre_s_y": [round(c, 4) for c in self.centre],
            "size": [round(c, 4) for c in self.size],
            "tilt": round(self.tilt, 3),
            **({"bend": round(self.bend, 3)} if self.bend else {}),
            "depth": round(self.depth, 4),
            "lod_depth": {str(k): round(v, 4) for k, v in sorted(self.lod_depth.items())},
            **({"note": self.note} if self.note else {}),
        }


def _fit_scale(base: tuple[float, float], room: tuple[float | None, float | None]) -> float:
    """Largest uniform scale up to 1 that fits both dimensions (None = unbounded)."""
    w, h = base
    if not (math.isfinite(w) and math.isfinite(h) and w > 0 and h > 0):
        raise ValueError(f"invalid plate size {base!r}")
    k = 1.0
    if room[0] is not None:
        if not math.isfinite(room[0]) or room[0] <= 0:
            raise ValueError(f"invalid plate width room {room[0]!r}")
        k = min(k, room[0] / w)
    if room[1] is not None:
        if not math.isfinite(room[1]) or room[1] <= 0:
            raise ValueError(f"invalid plate height room {room[1]!r}")
        k = min(k, room[1] / h)
    return k


def _forza_mesh(sections, end: str, place, z_mid: float):
    """Triangles of Forza plate quads (technique numberplate) at one end, finest LOD."""
    best = None
    for s in sections:
        for sub in s.subsections:
            if sub.material not in FORZA_PLATE_TECHNIQUES or sub.lod <= 0:
                continue
            pool = s.vertices_for(sub)
            for t in sub.triangles():
                pts = [place.point(pool[i].position) for i in t]
                cz = sum(p[2] for p in pts) / 3
                if (cz > z_mid) != (end == "front"):
                    continue
                if best is None or sub.lod < best[0]:
                    best = (sub.lod, [], s.name)
                if sub.lod == best[0]:
                    best[1].append(pts)
    return best


def _panel_under(tris, end: str, cs: float, cy: float, size: tuple[float, float]) -> str | None:
    """The body section nearest to the viewer under a Forza plate quad (the quad itself is not in `tris`). A Forza
    plate is filed under a section that need not be the panel it is on: the A4 Avant's is in bumperFrameR, behind
    the tailgate that carries it, so the plate went with the bumper in a crash. None: nothing under it."""
    dm = depth_map(
        tris,
        end,
        (cs - size[0] / 2 - 0.02, cs + size[0] / 2 + 0.02),
        (cy - size[1] / 2 - 0.02, cy + size[1] / 2 + 0.02),
    )
    ss, ys = dm.s_of(np.arange(dm.depth.shape[1])), dm.y_of(np.arange(dm.depth.shape[0]))
    inside = (np.abs(ss[None, :] - cs) <= size[0] / 2) & (np.abs(ys[:, None] - cy) <= size[1] / 2) & (dm.sec >= 0)
    if not inside.any():
        return None
    near = inside & (dm.depth <= dm.depth[inside].min() + 0.03)
    return dm.names[Counter(dm.sec[near].tolist()).most_common(1)[0][0]]


def run_widths(mask: np.ndarray) -> np.ndarray:
    """Per cell: the length (cells) of the horizontal run of True cells holding it (0 off the mask)."""
    out = np.zeros(mask.shape, np.int32)
    for i, row in enumerate(mask):
        edges = np.flatnonzero(np.diff(np.r_[0, row.astype(np.int8), 0]))
        for a, b in zip(edges[::2], edges[1::2]):
            out[i, a:b] = b - a
    return out


def dilate(mask: np.ndarray, cells: int) -> np.ndarray:
    """`mask` grown by `cells` in every direction (a square)."""
    out = mask.copy()
    height, width = mask.shape
    for di in range(-cells, cells + 1):
        for dj in range(-cells, cells + 1):
            src = mask[max(0, -di) : height - max(0, di), max(0, -dj) : width - max(0, dj)]
            out[max(0, di) : height - max(0, -di), max(0, dj) : width - max(0, -dj)] |= src
    return out


def _non_mount_mask(dm: DepthMap) -> np.ndarray:
    """Cells on exhaust or wing/spoiler sections: never fallback mounting faces (#277)."""
    return (dm.feat == FEAT_EXHAUST) | (dm.feat == FEAT_WING)


def face_cells(dm: DepthMap) -> np.ndarray:
    """Cells of the car's mounting face, not the underbody or cabin seen through a gap
    and not non-mount exhaust or wing/spoiler sections: within 0.3 m of the nearest
    surface near the centre line."""
    width = dm.depth.shape[1]
    centre_cols = slice(max(0, int(dm.col(-0.3))), min(width, int(dm.col(0.3)) + 1))
    finite = dm.depth[:, centre_cols][np.isfinite(dm.depth[:, centre_cols])]
    near = (dm.depth < float(finite.min()) + 0.3) if finite.size else np.isfinite(dm.depth)
    return near & ~_non_mount_mask(dm)


_REST_T_VALS = np.linspace(-BRACKET_TILT, BRACKET_TILT, int(round(2 * BRACKET_TILT / 0.01)) + 1)
_REST_B_VALS = np.linspace(0.0, BEND_MAX, int(round(BEND_MAX / 0.01)) + 1)
_REST_ABS_T = np.abs(_REST_T_VALS)


def rest(dm: DepthMap, rows: slice, cols: slice, centre: tuple[float, float], ok: np.ndarray):
    """(tilt, bend, d, gaps) of a plate with no face of its own resting on the cells
    `ok` of a window: the surface d + tilt (y - cy) + bend |s - cs| (flat, or bent
    back at its centre line) that touches the nearest cell and stands off the others
    least on average, each gap counted up to OPENING (a flat plate stood off
    a bumper curving back towards its sides by several centimetres at its corners).
    Tilt within BRACKET_TILT, bend within BEND_MAX."""
    cs, cy = centre
    ii, jj = np.nonzero(ok)
    d = dm.depth[rows, cols][ok]
    y = dm.y_of(ii + rows.start) - cy
    s = np.abs(dm.s_of(jj + cols.start) - cs)
    from dsfforza import _accel

    fast = _accel.plates_rest(d, y, s, _REST_T_VALS, _REST_ABS_T, _REST_B_VALS, OPENING)
    if fast is not None:
        best_ti, best_bi, lo_best, gaps_best = fast
        return float(_REST_T_VALS[best_ti]), float(_REST_B_VALS[best_bi]), lo_best, gaps_best
    # Separable evaluation: 51 tilts x N fits in L2 cache while stepping over 21 bends.
    base = d[None, :] - _REST_T_VALS[:, None] * y[None, :]
    bs = _REST_B_VALS[:, None] * s[None, :]
    buf = np.empty_like(base)
    best_score = np.inf
    best_ti = 0
    best_bi = 0
    n_d = float(len(d))
    for bi in range(len(_REST_B_VALS)):
        np.subtract(base, bs[bi : bi + 1], out=buf)
        lo_b = buf.min(axis=1)
        buf -= lo_b[:, None]
        np.minimum(buf, OPENING, out=buf)
        scores = buf.sum(axis=1) / n_d + 1e-4 * (_REST_ABS_T + _REST_B_VALS[bi])
        ti = int(np.argmin(scores))
        sc = float(scores[ti])
        # Ties (same score): smaller (ti, bi) wins in row-major (ti, bi) order.
        if sc < best_score or (sc == best_score and (ti < best_ti or (ti == best_ti and bi < best_bi))):
            best_score = sc
            best_ti = ti
            best_bi = bi
    rel_best = base[best_ti] - bs[best_bi]
    lo_best = float(rel_best.min())
    gaps_best = np.minimum(rel_best - lo_best, OPENING)
    return float(_REST_T_VALS[best_ti]), float(_REST_B_VALS[best_bi]), lo_best, gaps_best


def _fallback_note(
    end: str,
    prior_y: float,
    base: tuple[float, float],
    size: tuple[float, float],
    hide: float,
    mixed: float,
    on_lamp: float,
    on_non_mount: float,
) -> str:
    if on_lamp > LAMP_DROP:
        raise ValueError(f"{end} plate: no face clear of the lamps near y {prior_y:.2f} ({on_lamp:.0%} on a lamp)")
    if on_lamp + on_non_mount > LAMP_DROP:
        raise ValueError(
            f"{end} plate: no face clear of wings/exhausts near y {prior_y:.2f} ({on_lamp + on_non_mount:.0%} blocked)"
        )
    note = "no flat face of plate size"
    if size != base:
        note += f", shrunk to {size[0] / base[0]:.1f}"
    if hide > 0:
        note += f", hides {hide:.0%} badge/lamp/glass/exhaust/wing"
    if mixed > 0:
        note += f", {mixed:.0%} on other sections"
    return note


def _in_bounds_window(
    dm: DepthMap, centre: tuple[float, float], size: tuple[float, float], y_min: float
) -> tuple[slice, slice] | None:
    """Depth-map slices for a plate wholly inside `dm` and above `y_min`, or None.

    Prevents a candidate plate from sliding past the bottom (below ground) or top/side
    edges of `dm`, where clamping `slice(max(0, ...), min(height, ...))` would score
    only the few remaining in-bounds rows (#878)."""
    (s, y), (w, h) = centre, size
    height, width = dm.depth.shape
    dm_y0 = dm.y1 - height * PX
    dm_s1 = dm.s0 + width * PX
    if y - h / 2 < max(y_min, dm_y0) or y + h / 2 > dm.y1 or s - w / 2 < dm.s0 or s + w / 2 > dm_s1:
        return None
    r0 = int(round(dm.row(y + h / 2)))
    r1 = int(round(dm.row(y - h / 2))) + 1
    c0 = int(round(dm.col(s - w / 2)))
    c1 = int(round(dm.col(s + w / 2))) + 1
    if r0 < 0 or r1 > height or r1 <= r0 or c0 < 0 or c1 > width or c1 <= c0:
        return None
    return slice(r0, r1), slice(c0, c1)


def fallback_height(
    dm: DepthMap, prior_y: float, base: tuple[float, float], ground: float | None = None
) -> tuple[float, tuple, str]:
    """(height, size, note) of a plate with no face to sit on, at s = 0 (step 3).

    Within PRIOR_BAND of the host's height: where the plate stays wholly inside `dm`
    and above `ground` (never clipping below ground or off the depth map's top/bottom
    edge, #878), covers the car's face and hugs it best once rested on it (rest: a plate
    on a mounting pad or bracket, near-vertical, bent round a curved bumper), on one
    panel, and hiding no badge, lamp, glass or exhaust; shrunk (FALLBACK_SCALES, at
    least MIN_WIDTH wide) where that fits it between them. A grille may sit behind it, as
    on the real cars (the Mazda 2's lower bumper grille); the emblem slot above it
    may not (the host's height alone put the plate over the Mazda's emblem
    and bonnet edge). It keeps LAMP_MARGIN clear of lamps unless that only moves it
    onto lettering (EMBLEM_AREA); still over a lamp by more than LAMP_DROP, the end
    gets no plate (ValueError)."""
    height, _width = dm.depth.shape
    y_min = dm.y1 - height * PX if ground is None else ground
    face = face_cells(dm)
    # Badge cells in a run wider than BADGE_BAND are grille artwork drawn with a badge
    # technique (the BMW M1's nose band), not an emblem.
    badge = dm.feat == FEAT_BADGE
    emblem = badge & (run_widths(badge) * PX < BADGE_BAND)
    # Lamps and their covers (glass techniques of the lights family) get the margin;
    # windows only their own cells (a margin under the F430 GT's rear window moved
    # its plate off the boot lid).
    lamp = dm.feat == FEAT_LAMP
    near_lamp = dilate(lamp, int(round(LAMP_MARGIN / PX)))
    non_mount = _non_mount_mask(dm)
    hidden = emblem | near_lamp | non_mount | (dm.cls == CLASS["glass"])
    # ... and the plate the search picks with the lamps' own cells alone (EMBLEM_AREA).
    hidden_cells = emblem | lamp | non_mount | (dm.cls == CLASS["glass"])
    lettering = dilate(emblem, 1)
    sec_cls = ((dm.sec.astype(np.int32) + 1) << 4) | dm.cls.astype(np.int32)
    best = plain = None
    for k in FALLBACK_SCALES:
        if k < 1.0 and base[0] * k < MIN_WIDTH:
            continue
        size = (base[0] * k, base[1] * k)
        for dy in np.arange(-PRIOR_BAND, PRIOR_BAND + 0.001, PX):
            y = prior_y + float(dy)
            win = _in_bounds_window(dm, (0.0, y), size, y_min)
            if win is None:
                continue
            r, c_ = win
            ok = face[r, c_]
            cover = float(ok.mean())
            gap, mixed = 1.0, 1.0
            if ok.sum() > 6:
                # The mean gap under the plate once tilted and bent onto the face (rest),
                # including protruding non-mount wing struts or exhausts in the window so a
                # candidate cannot hide behind them only to be pushed out by lod_depths.
                rest_mask = ok | (np.isfinite(dm.depth[r, c_]) & non_mount[r, c_])
                gap = float(rest(dm, r, c_, (0.0, y), rest_mask)[3].mean())
                # Section and material boundaries (bonnet shut line, bumper to body, the
                # edge of a grille): the plate on one surface.
                sc_ok = sec_cls[r, c_][ok]
                mixed = 1.0 - int(np.bincount(sc_ok).max()) / float(ok.sum())
            hide = float(hidden[r, c_].mean())
            cost = GAP_COST * gap + 0.1 * abs(float(dy)) + MIX_COST * mixed + SHRINK_COST * (1.0 - k)
            if float(emblem[r, c_].mean()) > HIDE_NONE:
                cost += HIDE_STEP
            on_emblem = float(lettering[r, c_].mean())
            pick = (y, size, hide, mixed, float(lamp[r, c_].mean()), on_emblem, float(non_mount[r, c_].mean()))
            key = (round(cover, 1), -(cost + HIDE_COST * hide))
            if best is None or key > best[0]:
                best = (key, *pick)
            cells_hide = float(hidden_cells[r, c_].mean())
            key = (round(cover, 1), -(cost + HIDE_COST * cells_hide))
            if plain is None or key > plain[0]:
                plain = (key, y, size, cells_hide, mixed, *pick[4:])
    if best is None:  # the host's height maps outside the depth map (plan() skips the end)
        raise ValueError(f"{dm.end} plate: no body surface near y {prior_y:.2f}")
    if best[6] > max(EMBLEM_AREA, plain[6]):
        best = plain
    _, y, size, hide, mixed, on_lamp, _, on_non_mount = best
    note = _fallback_note(dm.end, prior_y, base, size, hide, mixed, on_lamp, on_non_mount)
    return y, size, note


def window_search(
    dm: DepthMap, base: tuple[float, float], prior_y: float, ground: float, face_down: float, allow_recess: bool = True
):
    """(source, (s, y), tilt, size, note) of a plate-sized window on a flat face near the
    host's plate height: "recess" when its border ring steps out, else "flat"; None
    when there is neither."""
    height, width = dm.depth.shape
    wcols, wrows = int(round(base[0] / PX)), int(round(base[1] / PX))
    centre_col = dm.col(0.0)
    all_surf = ((dm.cls == 1) | (dm.cls == 2)) & np.isfinite(dm.depth)
    cands = []
    for top in range(height - wrows):
        cy = float(dm.y_of(top + (wrows - 1) / 2))
        if (
            cy - base[1] / 2 - ground < VANILLA_PLATE_GROUND[0]
            or cy + base[1] / 2 - ground > VANILLA_PLATE_GROUND[1]
            or abs(cy - prior_y) > WIDE_BAND
        ):
            continue
        for off in (-4, -2, 0, 2, 4):
            c0 = int(round(centre_col - (wcols - 1) / 2)) + off
            if c0 < 3 or c0 + wcols + 3 > width or top < 3 or top + wrows + 3 > height:
                continue
            rows, cols = slice(top, top + wrows), slice(c0, c0 + wcols)
            surf = all_surf[rows, cols]
            if surf.mean() < 0.97:
                continue
            fit = fit_plane(dm, rows, cols, surf)
            if fit is None or fit[2] > FLAT_RMS or not -face_down <= fit[0] <= MAX_TILT:
                continue
            b, c, rms, _ = fit
            # Border ring 3 cells wide: a recess's walls are nearer the viewer.
            ring_rows, ring_cols = slice(top - 3, top + wrows + 3), slice(c0 - 3, c0 + wcols + 3)
            ring = dm.depth[ring_rows, ring_cols]
            ii, jj = np.mgrid[ring_rows, ring_cols]
            inner = (ii >= top) & (ii < top + wrows) & (jj >= c0) & (jj < c0 + wcols)
            pred = b * dm.y_of(ii) + c
            sel = ~inner & np.isfinite(ring)
            proud = float(np.mean((ring - pred)[sel] < -RECESS_STEP)) if sel.any() else 0.0
            s = float(dm.s_of(c0 + (wcols - 1) / 2))
            cands.append((proud, rms, cy, s, b, c, top, c0))
    pick = None
    if cands:
        recess = [k for k in cands if k[0] >= 0.3 and abs(k[2] - prior_y) <= PRIOR_BAND]
        # A flat face without walls is weak evidence (the Skyline R32's boot face won
        # over its bumper's mounting pad): only near the host's height.
        near = [k for k in cands if abs(k[2] - prior_y) <= FLAT_BAND]
        # Then the car's own recess further from the host's height, before a plate on
        # no face (the Audi RS2's rear bumper recess under its tail lamp band,
        # the host's plate on its boot lid).
        far = [k for k in cands if k[0] >= 0.3]
        if allow_recess and (recess or (far and not near)):
            source = "recess"
            pick = max(recess or far, key=lambda k: k[0] - 0.5 * abs(k[2] - prior_y) - 2.0 * abs(k[3]))
        elif near:
            source = "flat"
            pick = min(near, key=lambda k: abs(k[2] - prior_y) + 2.0 * abs(k[3]))
    if pick is None:
        return None
    proud, rms, cy, cs, b, c, top, c0 = pick
    # Centre on the face: walk out from the window centre along its row and
    # column while the cells stay on the plane.
    ci, cj = int(round(dm.row(cy))), int(round(dm.col(cs)))

    def on(i, j):
        if not (0 <= i < height and 0 <= j < width):
            return False
        d = dm.depth[i, j]
        return np.isfinite(d) and dm.cls[i, j] in SURFACE_CLASSES and abs(d - (b * float(dm.y_of(i)) + c)) < COPLANAR

    def walk(di, dj, limit):
        n = 0
        while n < limit and on(ci + di * (n + 1), cj + dj * (n + 1)):
            n += 1
        return n, n < limit

    left, lb = walk(0, -1, 45)
    right, rb = walk(0, 1, 45)
    up, ub = walk(-1, 0, 25)
    down, db = walk(1, 0, 25)
    room_w = (left + right + 1) * PX - 0.02 if lb and rb else None
    room_h = (up + down + 1) * PX - 0.015 if ub and db else None
    # A face much smaller than the window that found it is a walk stopped
    # by a seam or a hole, not the recess's walls.
    if room_w is not None and room_w < 0.75 * base[0]:
        room_w = None
    if room_h is not None and room_h < 0.6 * base[1]:
        room_h = None
    if room_w is not None:
        cs = float(dm.s_of(cj + (right - left) / 2))
    if room_h is not None:
        cy = float(dm.y_of(ci + (down - up) / 2))
    k = max(WINDOW_MIN_FIT, _fit_scale(base, (room_w, room_h)))
    size = (base[0] * k, base[1] * k)
    note = (
        f"window rms {rms * 1000:.1f} mm, recess border {proud:.2f}, room "
        f"{'-' if room_w is None else f'{room_w:.2f}'} x {'-' if room_h is None else f'{room_h:.2f}'}"
    )
    return source, (cs, cy), b, size, note


def _plan_pocket(dm: DepthMap, base: tuple[float, float], prior_y: float, ground: float, face_down: float, lamps):
    """Best usable, emblem-clear rear pocket placement ((cs, cy), size, tilt, note) or None."""
    usable = usable_pockets(pockets(dm, ground, face_down))
    if not usable:
        return None
    hidden = _pocket_hidden(dm)
    fits = [(p, _fit_in_pocket(dm, p, base, hidden)) for p in usable]
    clear = [(p, f) for p, f in fits if f[2] <= POCKET_EMBLEM_DROP]
    pocket = choose_pocket([p for p, _ in clear], prior_y, lamps)
    if pocket is None:
        return None
    (cs, cy), size, _ = next(f for p, f in clear if p is pocket)
    note = (
        f"pocket {pocket.size[0]:.2f} x {pocket.size[1]:.2f}, walls "
        + "/".join("-" if w == 0 else f"{w * 100:.0f}" for w in pocket.walls)
        + " cm"
    )
    return (cs, cy), size, pocket.tilt, note


def _rest_fallback(
    dm: DepthMap, rows: slice, cols: slice, centre: tuple[float, float], size: tuple[float, float], ok: np.ndarray
) -> tuple[float, float, float, np.ndarray]:
    """(tilt, bend, depth, surf_mask) of a host-fallback plate, rejecting poses where at
    least UNBACKED_DROP of the plate has no valid mounting surface behind it (#277)."""
    face = face_cells(dm)
    non_mount = _non_mount_mask(dm)
    on_face = ok & face[rows, cols]
    rest_mask = on_face | (ok & non_mount[rows, cols])
    b, bend, nearest, _ = rest(dm, rows, cols, centre, rest_mask if rest_mask.sum() >= 6 else ok)
    depth = nearest - PROUD
    pr, pc = _plate_cells(dm, centre, size)
    p_win = dm.depth[pr, pc]
    p_ok = np.isfinite(p_win)
    ii, jj = np.mgrid[pr, pc]
    plane = depth + b * (dm.y_of(ii) - centre[1]) + bend * np.abs(dm.s_of(jj) - centre[0])
    p_open = ~p_ok | (p_win - plane > OPENING)
    p_blocked = (dm.feat[pr, pc] == FEAT_LAMP) | non_mount[pr, pc] | (dm.cls[pr, pc] == CLASS["glass"]) | ~face[pr, pc]
    (cs, cy), (w, h) = centre, size
    raw_r = max(0, math.floor(dm.row(cy - h / 2)) + 1 - math.ceil(dm.row(cy + h / 2)))
    raw_c = max(0, math.floor(dm.col(cs + w / 2)) + 1 - math.ceil(dm.col(cs - w / 2)))
    total = raw_r * raw_c
    backed = int((~(p_open | p_blocked)).sum()) if p_win.size else 0
    unbacked = 1.0 - backed / total if total else 1.0
    if unbacked >= UNBACKED_DROP:
        raise ValueError(f"{dm.end} plate: no solid mounting face near y {centre[1]:.2f} ({unbacked:.0%} unbacked)")
    return b, bend, depth, (on_face if on_face.sum() >= 6 else ok)


def _bone_section(bone: str) -> str:
    """Fallback damage section name from an FH4 plate locator's skeleton bone."""
    low = bone.lower()
    if "trunk" in low:
        return "trunk"
    if "bumperr" in low:
        return "bumperRa"
    if "bumperf" in low:
        return "bumperFa"
    return "body"


def _scene_locator(plate_locators, end: str, place, z_mid: float):
    """(dsf_pts, dsf_nrm, bone) of the FH4 scene Plate locator at `end`, or None.

    End classification uses geometry centroid (cz > z_mid) and outward normal sign,
    never filename (`fplate*` files are rear plates on 21 FH4 player cars).
    """
    picked = None
    for loc in plate_locators:
        pos = np.asarray(loc.positions, dtype=np.float64)
        nrm = np.asarray(loc.normals, dtype=np.float64)
        if pos.ndim != 2 or pos.shape[1] != 3 or not len(pos) or not np.isfinite(pos).all():
            continue
        dsf_pts = np.empty_like(pos)
        dsf_pts[:, 0] = -pos[:, 0]
        dsf_pts[:, 1] = pos[:, 1] + place.dy
        dsf_pts[:, 2] = -pos[:, 2] + place.dz
        cz = float(dsf_pts[:, 2].mean())
        if (cz > z_mid) != (end == "front"):
            continue
        dsf_nrm = np.empty_like(nrm)
        dsf_nrm[:, 0] = -nrm[:, 0]
        dsf_nrm[:, 1] = nrm[:, 1]
        dsf_nrm[:, 2] = -nrm[:, 2]
        nd = dsf_nrm[:, 2] if end == "rear" else -dsf_nrm[:, 2]
        if not np.any(nd < -0.5):
            continue
        if picked is None or (cz > picked[0] if end == "front" else cz < picked[0]):
            picked = (cz, dsf_pts, dsf_nrm, loc.bone)
    return None if picked is None else picked[1:]


def _locator_depth_and_surface(
    tris,
    end: str,
    centre: tuple[float, float],
    size: tuple[float, float],
    tilt: float,
    bend: float,
    d_back: float,
    bone: str,
) -> tuple[float, str, bool]:
    """Snap locator depth and damage section to LOD-1 body behind the plate rectangle.

    Falls back to the locator's rear plane and skeleton bone when unbacked within OPENING.
    """
    cs, cy = centre
    w, h = size
    window = (cs - w / 2, cs + w / 2), (cy - h / 2, cy + h / 2)
    is_pack = isinstance(tris, tuple) and len(tris) == 4 and isinstance(tris[0], np.ndarray)
    if is_pack and len(tris[0]):
        w_tris = _body_tris_slice(tris, window_triangles(tris[0], end, *window))
    elif not is_pack and tris:
        corners = np.array([t[0] for t in tris], dtype=np.float64).reshape(-1, 3, 3)
        w_tris = [tris[i] for i in window_triangles(corners, end, *window)]
    else:
        w_tris = tris
    dm = depth_map(w_tris, end, *window)
    win = dm.depth
    ok = np.isfinite(win)
    if ok.any():
        ii, jj = np.mgrid[0 : win.shape[0], 0 : win.shape[1]]
        plane_off = tilt * (dm.y_of(ii) - cy) + bend * np.abs(dm.s_of(jj) - cs)
        body_rel = win - plane_off
        backed = ok & (body_rel - d_back <= OPENING)
        if backed.sum() / max(1, win.size) > 1.0 - UNBACKED_DROP:
            depth = float(np.min(body_rel[backed])) - PROUD
            sec_idx = Counter(dm.sec[backed].ravel().tolist()).most_common(1)[0][0]
            surface = dm.names[sec_idx] if sec_idx >= 0 else _bone_section(bone)
            return depth, surface, True
        if backed.any():
            return min(d_back, float(np.min(body_rel[backed]))) - PROUD, _bone_section(bone), False
    return d_back - PROUD, _bone_section(bone), False


def _plan_scene_locator(tris, end: str, host: HostPlate, scene_locator) -> Plate:
    """Place a DSF plate from an FH4 stock Plate base slab (US or EU aspect fitted)."""
    dsf_pts, dsf_nrm, bone = scene_locator
    v = np.empty_like(dsf_pts, dtype=np.float64)
    if end == "rear":
        v[:, 0], v[:, 1], v[:, 2] = -dsf_pts[:, 0], dsf_pts[:, 1], dsf_pts[:, 2]
        nd = dsf_nrm[:, 2]
    else:
        v[:, 0], v[:, 1], v[:, 2] = dsf_pts[:, 0], dsf_pts[:, 1], -dsf_pts[:, 2]
        nd = -dsf_nrm[:, 2]
    if not v.size or not np.isfinite(v).all():
        raise ValueError(f"{end} plate: non-finite scene plate locator")
    fv = v[nd < -0.5]
    if len(fv) < 4:
        fv = v
    bv = v[nd > 0.5]
    if not len(bv):
        bv = v
    s0, s1 = float(fv[:, 0].min()), float(fv[:, 0].max())
    y0, y1 = float(fv[:, 1].min()), float(fv[:, 1].max())
    cs, cy = 0.5 * (s0 + s1), 0.5 * (y0 + y1)
    w, hy = s1 - s0, y1 - y0
    if not (w > 0 and hy > 0):
        raise ValueError(f"{end} plate: degenerate scene plate locator ({w:.4f} x {hy:.4f})")
    a_full = np.c_[fv[:, 1] - cy, np.abs(fv[:, 0] - cs), np.ones(len(fv))]
    (tilt_raw, _, _), *_ = np.linalg.lstsq(a_full, fv[:, 2], rcond=None)
    tilt = float(np.clip(tilt_raw, -MAX_TILT, MAX_TILT))
    slant = math.hypot(1.0, tilt)
    h_slant = hy * slant
    aspect = w / h_slant
    is_eu = aspect > EU_PLATE_ASPECT
    if is_eu:
        base_w, base_h = host.size
        k = min(1.0, w / base_w, h_slant / base_h)
        size = (base_w * k, (base_h * k) / slant)
    else:
        size = (w, hy)
    in_w = np.abs(fv[:, 0] - cs) <= size[0] / 2 + PX / 2
    fvw = fv[in_w] if in_w.sum() >= 6 else fv
    a_bend = np.c_[np.abs(fvw[:, 0] - cs), np.ones(len(fvw))]
    (bend_raw, _), *_ = np.linalg.lstsq(a_bend, fvw[:, 2] - tilt * (fvw[:, 1] - cy), rcond=None)
    bend = float(np.clip(bend_raw, 0.0, BEND_MAX))
    if bend * (size[0] / 2) < LOCATOR_FLAT_DEFLECTION:
        bend = 0.0
    d_back = float(np.median(bv[:, 2] - tilt * (bv[:, 1] - cy) - bend * np.abs(bv[:, 0] - cs)))
    depth, surface, snapped = _locator_depth_and_surface(tris, end, (cs, cy), size, tilt, bend, d_back, bone)
    kind = "eu" if is_eu else "us"
    note = f"fh4 locator ({kind} {w:.2f} x {h_slant:.2f} m, {'body snap' if snapped else 'unbacked'})"
    return Plate(end, (cs, cy), size, tilt, depth, "forza-locator", surface, note=note, bend=bend)


def plan_end(
    tris,
    end: str,
    host: HostPlate,
    prior_y: float,
    ground: float,
    half_width: float,
    forza_mesh=None,
    lamps=(),
    allow_recess: bool = True,
    at=None,
    scale: float = 1.0,
    out: float = 0.0,
    *,
    lean: bool = False,
    scene_locator=None,
) -> Plate:
    base = host.size
    if not (math.isfinite(base[0]) and math.isfinite(base[1]) and base[0] > 0 and base[1] > 0):
        raise ValueError(f"{end} plate: invalid host plate size {base!r}")
    base = (base[0] * scale, base[1] * scale)  # PLATE_PLACEMENT "scale" (the SFPD fork), whatever places the plate
    if forza_mesh is not None and at is None:  # (a hand placement wins over Forza's own plate too)
        _, mesh, name = forza_mesh
        v = np.array([view_coords(end, p) for t in mesh for p in t], dtype=float)
        if not v.size or not np.isfinite(v).all():
            raise ValueError(f"{end} plate: non-finite Forza plate mesh on {name}")
        lo, hi = v.min(axis=0), v.max(axis=0)
        # Forza's own plate quad dimensions (all 34 quads across the 721-car roster have
        # aspect 1.83..2.11, matching DSF's 108 x 57 = 1.90:1 plate atlas rect).
        size = (float(hi[0] - lo[0]), float(hi[1] - lo[1]))
        if not (size[0] > 0 and size[1] > 0):
            raise ValueError(f"{end} plate: degenerate Forza plate mesh on {name} ({size[0]:.4f} x {size[1]:.4f})")
        a = np.c_[v[:, 1], np.ones(len(v))]
        (b, _), *_ = np.linalg.lstsq(a, v[:, 2], rcond=None)
        b = float(np.clip(b, -MAX_TILT, MAX_TILT))
        cs, cy = float(lo[0] + hi[0]) / 2, float(lo[1] + hi[1]) / 2
        depth = float(min(v[:, 2] - b * (v[:, 1] - cy))) - 0.002
        return Plate(end, (cs, cy), size, b, depth, "forza-mesh", _panel_under(tris, end, cs, cy, size) or name)
    if scene_locator is not None:
        return _plan_scene_locator(tris, end, host, scene_locator)

    dm = depth_map(tris, end, (-half_width, half_width), (ground + 0.05, ground + 1.6))
    height, width = dm.depth.shape
    face_down = max(FACE_DOWN, -host.tilt)
    # placed by hand (PLATE_PLACEMENT "at", the SFPD fork): the centre is given, the surface under it is read
    pocket = _plan_pocket(dm, base, prior_y, ground, face_down, lamps) if end in POCKET_ENDS and at is None else None
    found = window_search(dm, base, prior_y, ground, face_down, allow_recess) if pocket is None and at is None else None
    if pocket is not None:
        source = "pocket"
        (cs, cy), size, b, note = pocket
    elif found is not None:
        source, (cs, cy), b, size, note = found
    elif at is not None:
        source, (cs, cy), b = "manual", at, 0.0
        size = base
        note = "placed by hand"
    else:
        source, cs = "host", 0.0
        b = 0.0
        cy, size, note = fallback_height(dm, prior_y, base, ground)
    # Final plane over the plate's own cells: tilt from the fit, then out to the
    # nearest surface so no cell pokes through. Pocket plates use exact inside-plate
    # cell centres (matching lod_depths's window) so a sloping side wall or overhang
    # just outside the plate never pushes it out into mid-air.
    if source == "pocket":
        rows, cols = _plate_cells(dm, (cs, cy), size)
    else:
        rows = slice(
            max(0, int(round(dm.row(cy + size[1] / 2)))), min(height, int(round(dm.row(cy - size[1] / 2))) + 1)
        )
        cols = slice(max(0, int(round(dm.col(cs - size[0] / 2)))), min(width, int(round(dm.col(cs + size[0] / 2))) + 1))
    if fit_plane(dm, rows, cols) is None:
        raise ValueError(f"{end} plate: no body surface at y {cy:.2f}")
    win = dm.depth[rows, cols]
    ok = np.isfinite(win)
    bend = 0.0
    if source == "pocket":
        # The floor under the plate itself (the seed's column saw a few cells of it).
        fit = fit_plane(dm, rows, cols, ok & np.isin(dm.cls[rows, cols], SURFACE_CLASSES))
        if fit is not None:
            b = float(np.clip(fit[0], -face_down, MAX_TILT))
    if source == "manual" and lean:
        fit = fit_plane(dm, rows, cols, ok)
        if fit is not None:
            b = float(np.clip(fit[0], -face_down, MAX_TILT))
    if source == "host":
        b, bend, depth, surf_mask = _rest_fallback(dm, rows, cols, (cs, cy), size, ok)
    else:
        ii, _ = np.mgrid[rows, cols]
        depth = float(np.min(win[ok] - b * (dm.y_of(ii[ok]) - cy))) - PROUD - (out if source == "manual" else 0.0)
        surf_mask = ok
    surface_idx = Counter(dm.sec[rows, cols][surf_mask].ravel().tolist()).most_common(1)[0][0]
    return Plate(
        end,
        (cs, cy),
        size,
        b,
        depth,
        source,
        dm.names[surface_idx] if surface_idx >= 0 else "body",
        note=note,
        bend=bend,
    )


def window_triangles(corners: np.ndarray, end: str, s_range, y_range) -> list[int]:
    """Indices, in order, of the triangles (DSF corners, n x 3 x 3) whose bounding box
    seen from `end` overlaps s_range x y_range: every triangle that can cover a cell
    centre of depth_map over that window, whose centres lie inside it (#595). A
    triangle spanning the window with all its corners outside it is kept."""
    across = -corners[:, :, 0] if end == "rear" else corners[:, :, 0]
    up = corners[:, :, 1]
    (s0, s1), (y0, y1) = s_range, y_range
    hit = (across.max(1) >= s0) & (across.min(1) <= s1) & (up.max(1) >= y0) & (up.min(1) <= y1)
    return np.flatnonzero(hit).tolist()


DEFAULT_SIZE = (0.26, 0.122)  # vanilla median quad: a plate placed by hand where the host has none (the SFPD fork)
MOUNT_SECTIONS = ("trunk", "bumperr")  # Forza sections a rear plate is mounted on: their damage rule is the plate's
MOUNT_REACH = 0.12  # a plate on the plain body this near one of them (m) goes with it


def _mount_section(tris, plate: Plate) -> str | None:
    """The trunk lid or rear bumper section nearest a rear plate that sits on a plain body section, if one is within
    MOUNT_REACH: the plate then takes that section's damage panel instead of the host panel its triangles lie nearest
    (the TT's plate on its boot lid hung on the bumper, a Camaro's bumper plate on the chassis)."""
    s, y = plate.centre
    c = np.array([-s, y, plate.depth])
    best, name = MOUNT_REACH, None
    corners, _cls, names, _feat = tris  # _body_tris_slice's packed triangles
    names = np.asarray(names, dtype=object)
    for sec in {n for n in names.tolist() if n.lower().startswith(MOUNT_SECTIONS)}:
        pts = np.asarray(corners[names == sec], float).reshape(-1, 3)
        if not len(pts):
            continue
        d = float(np.linalg.norm(pts - c, axis=1).min())
        if d < best:
            best, name = d, sec
    return name


def lod_depths(plate: Plate, sections, lods, place, cache: dict | None = None) -> None:
    """Per LOD: the plate's d, moved out if that LOD's surface is nearer than
    the plate anywhere under it. `cache` keeps each LOD's body triangles (and
    their corners as an array) for the other end's plate."""
    s, y = plate.centre
    w, h = plate.size
    window = (s - w / 2, s + w / 2), (y - h / 2, y + h / 2)  # the plate's rectangle
    cache = {} if cache is None else cache
    for lod in lods:
        if lod not in cache:
            pack = _body_triangles_arrays(sections, lod, place)
            cache[lod] = (pack, pack[0])
        all_tris, corners = cache[lod]
        w_idx = window_triangles(corners, plate.end, *window)
        tris = _body_tris_slice(all_tris, w_idx) if isinstance(all_tris, tuple) else [all_tris[i] for i in w_idx]
        dm = depth_map(tris, plate.end, *window)
        ok = np.isfinite(dm.depth)
        d = plate.depth
        if ok.any():
            ii, jj = np.nonzero(ok)
            plane = plate.tilt * (dm.y_of(ii) - y) + plate.bend * np.abs(dm.s_of(jj) - s)
            nearest = float(np.min(dm.depth[ok] - plane)) - PROUD
            if nearest < d:
                d = max(nearest, plate.depth - LOD_PUSH_LIMIT)
        plate.lod_depth[lod] = d


@dataclass
class PlatePlan:
    plates: list
    dropped: list  # Forza numberplate sections/techniques replaced
    report: dict

    def sections(self, template_version: int, lods) -> list:
        return [plate_section(p, template_version, lods) for p in self.plates]


def plan(
    car_body,
    place,
    ground: float,
    host: HostPlates | None,
    lods,
    log=print,
    skip_ends=(),
    placement=None,
    *,
    plate_locators=(),
) -> PlatePlan:
    """Plates for the converted car: one per end in `host` (or standard DSF front+rear
    plates from `standard_plates()` when `host` is None: zero donor MODL reads), but the ends in `skip_ends`
    (the SFPD fork's has_no_front_plate); `placement` (plate_placement) places a plate by hand."""
    host_is_standard = host is None
    if host is None:
        host = standard_plates()
    first = 1 if 1 in lods else min(lods)
    pack = _body_triangles_arrays(car_body, first, place)
    corners = pack[0]
    if not len(corners):
        return PlatePlan([], [], {"plates": {}})
    by_lod = {first: (pack, corners)}  # for lod_depths
    y_min = float(corners[:, :, 1].min())
    y_max = float(corners[:, :, 1].max())
    z_min = float(corners[:, :, 2].min())
    z_max = float(corners[:, :, 2].max())
    z_mid = (z_max + z_min) / 2
    half_width = min(0.9, float(np.abs(corners[:, :, 0]).max()) + 0.02)
    z_cent = ((corners[:, 0, 2] + corners[:, 1, 2]) + corners[:, 2, 2]) / 3
    by_end = {
        "front": _body_tris_slice(pack, z_cent > z_mid),
        "rear": _body_tris_slice(pack, z_cent <= z_mid),
    }
    plates, report = [], {}
    hy0, hy1 = host.body_y
    for end in ("rear", "front"):
        hp = host.plates.get(end)
        by_hand = (placement or {}).get(end, {}).get("at")
        if hp is None and by_hand is not None:  # a host without a plate here (a pickup): a default one
            hp = HostPlate(
                end, (by_hand[0], by_hand[1], 0.0), DEFAULT_SIZE, (0, 0), 0
            )  # (the SFPD fork's default plate)
        if end in skip_ends:
            report[end] = {"source": "none", "note": "no plate at this end on this car"}
            continue
        if hp is None:
            report[end] = {"source": "none", "note": "the host has no plate here"}
            continue
        # TODO(fit, #527): the host plate's height share of its body box, a vanilla prior for
        # where the Forza car carries its plate.
        t = (hp.centre[1] - hy0) / max(1e-6, hy1 - hy0)
        prior_y = y_min + t * (y_max - y_min)
        mesh = _forza_mesh(car_body, end, place, z_mid)
        locator = _scene_locator(plate_locators, end, place, z_mid) if plate_locators and mesh is None else None
        lamps = plate_lamps(car_body, end, place, z_mid, first)
        host_y = prior_y
        if lamps and end in POCKET_ENDS:
            prior_y = lamp_height(lamps, hp.size[1], lamp_aim(car_body, end, place, z_mid, first))
        chosen = (placement or {}).get(end, {})
        if (
            "height" in chosen
        ):  # where the real car carries its plate: centre height above the ground, m (the SFPD fork)
            prior_y = ground + chosen["height"]
        try:
            p = plan_end(
                by_end[end],
                end,
                hp,
                prior_y,
                ground,
                half_width,
                mesh,
                lamps,
                allow_recess=not chosen.get("no_recess"),
                at=(chosen["at"][0], chosen["at"][1] + place.dy) if chosen.get("at") is not None else None,
                scale=chosen.get("scale", 1.0),
                out=chosen.get("out", 0.0),
                lean=chosen.get("lean", False),
                scene_locator=None
                if chosen.get("at") is not None
                else locator,  # (a hand placement wins over a scene's)
            )
        except ValueError as error:
            report[end] = {"source": "none", "note": str(error)}
            log(f"plates: {error}")
            continue
        if end == "rear" and not p.surface.lower().startswith(MOUNT_SECTIONS):
            p.surface = _mount_section(by_end[end], p) or p.surface
        if chosen.get(
            "panel"
        ):  # by hand: the plate goes with this panel's damage rule (damage/host.py), whatever section it lies on
            p.surface = chosen["panel"]
        lod_depths(p, car_body, sorted(lods), place, by_lod)
        plates.append(p)
        report[end] = {
            **p.report(),
            "host": {
                "centre": [round(c, 3) for c in hp.centre],
                "size": [round(c, 3) for c in hp.size],
                "pair": list(hp.pair),
                "tilt": round(hp.tilt, 3),
                **({"spec": "standard"} if host_is_standard else {}),
            },
            "prior_y": round(prior_y, 3),
            **({"host_y": round(host_y, 3), "plate_lamps": [[round(c, 3) for c in b] for b in lamps]} if lamps else {}),
        }
    dropped = sorted({s.name for s in car_body for sub in s.subsections if sub.material in FORZA_PLATE_TECHNIQUES})
    return PlatePlan(plates, dropped, {"plates": report, "dropped_forza_plates": dropped})


# --- the synthetic section ------------------------------------------------------------------


def plate_section(p: Plate, version: int, lods) -> carbin.Section:
    """A Forza-space section holding the plate quad on every LOD. Placement is
    undone here (forza2dsf.add_geometry places it again)."""
    u0, v0, u1, v1 = PLATE_UV
    w, h = p.size
    # Columns across the plate seen from the viewer: (ds, u, side); a bent plate
    # has a third along its centre line.
    columns = [(-w / 2, u0, -1), (w / 2, u1, 1)]
    if p.bend:
        columns.insert(1, (0.0, (u0 + u1) / 2, 0))
    pool, subs = [], []
    extra_len = 4 if version == 3 else 8
    for lod in sorted(lods):
        base = len(pool)
        # Top row left to right, then the bottom row (AO bytes: tl, tr, br, bl).
        for row, (dy, v) in enumerate(((h / 2, v0), (-h / 2, v1))):
            for ds, u, side in columns:
                k = (0, 1)[side > 0] if row == 0 else (3, 2)[side > 0]
                pool.append(
                    carbin.Vertex(
                        p.point(ds, dy, lod),
                        (u, v),
                        (0.0, 0.0),
                        p.normal(side),
                        bytes([PLATE_AO[k]]) + bytes(extra_len - 1),
                    )
                )
        # Outward winding per panel: (tl, bl, br), (tl, br, tr) seen from the viewer.
        idx = []
        n = len(columns)
        for c in range(n - 1):
            tl, tr, bl, br = base + c, base + c + 1, base + n + c, base + n + c + 1
            idx += [tl, bl, br, tl, br, tr]
        subs.append(carbin.SubSection(PLATE_TECHNIQUE, lod, 4, (0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0), idx))
    section = carbin.Section(
        f"{p.surface}{SECTION_SUFFIX}{p.end}",
        (0.0, 0.0, 0.0),
        (0.0, 0.0, 0.0),
        (0.0, 0.0, 0.0),
        pool,
        pool,
        subs,
        version,
    )
    return section


def to_forza(section: carbin.Section, place) -> carbin.Section:
    """Undo `place` on a section built in DSF coordinates (Placement is a
    180-degree turn about y plus a translation)."""
    out = copy.copy(section)
    verts = []
    for v in section.lod_vertices:
        x, y, z = v.position
        nx, ny, nz = v.normal
        verts.append(carbin.Vertex((-x, y - place.dy, -(z - place.dz)), v.uv0, v.uv1, (-nx, ny, -nz), v.extra))
    out.lod_vertices = out.lod0_vertices = verts
    return out


# Cars that wear no licence plate at all: the numbered race cars and the track-only specials
# (media names, lower case). Their Forza plate quads are dropped and none is added (conversion.py).
NO_PLATES = frozenset(
    # FM3's race cars its gamedb types as production cars (CarTypeID 1): touring cars and stock cars
    (
        "aud_a4touring_08",
        "koe_ccgt_08",  # (the user, 2026-12-28)
        "mer_cclasstouring_08",
        "che_montecarlossstockcar_07",
        "dod_chargerstockcar_07",
        "for_fusionstockcar_07",
        "dod_xbox360charger_08",
        "por_996gt1_98",
        "toy_mrstomsw123_02",
    )
    + (
        "acu_15_arx01b_08",
        "acu_26_arx01b_08",
        "acu_66_arx01b_08",
        "acu_66_arx02a_09",
        "acu_66_jharx02a_09",
        "ast_007_amrlola_09",
        "ast_007_dbr9_06",
        "ast_009_amrone_11",
        "ast_009_dbr9_08",
        "ast_6_amrlola_11",
        "aud_14_r10_10",
        "aud_2_a4_11",
        "aud_2_r10_08",
        "aud_2_r15_11",
        "aud_2_r15tdi_09",
        "aud_2_r8_06",
        "aud_2_sportquattro_86",
        "aud_3_a4_11",
        "aud_3_r18tdi_11",
        "aud_4_a4_11",
        "aud_5_a4_11",
        "aud_6_a4_11",
        "aud_8_ttr_04",
        "aud_r8lms_09",
        "ben_7_speed8_03",
        "bmw_15_lmr_99",
        "bmw_2_m3gtr_05",
        "bmw_6_m3gtr_01",
        "bmw_79_m3gt2_10",
        "bmw_92_m3gtr_09",
        "bmw_z4gt3_10",
        "cad_6_lmp_02",
        "che_2_montecarloss_11",
        "che_3_corvettec5r_04",
        "che_4_corvettec6r_06",
        "che_4_corvettezr1_11",
        "che_55_flm09_10",
        "che_89_flm09_10",
        "che_99_flm09_10",
        "dod_11_vipercc_08",
        "dod_126_vipergtsr_03",
        "dod_2_vipercc_08",
        "dod_91_vipergtsr_00",
        "dod_vipercc_03",
        "dod_vipersrt10acrx_12",
        "fer_12_333sp_98",
        "fer_2_312pb_72",
        "fer_458challenge_11",
        "fer_599xx_10",
        "fer_599xxevolution_12",
        "fer_62_f430gt_06",
        "fer_62_f458_11",
        "fer_83_f430gt_10",
        "fer_89_f430gt_10",
        "fer_90_f430gt_08",
        "fer_f40competizione_89",
        "fer_f50gt_96",
        "fer_fxx_05",
        "for_17_fgfalcon_11",
        "for_19_fgfalcon_11",
        "for_1_fusion_11",
        "for_40_gtr_09",
        "for_4_fgfalcon_11",
        "for_5_fgfalcon_11",
        "for_9_fgfalcon_11",
        "hol_11_commodoreve_11",
        "hol_1_commodoreve_11",
        "hol_33_commodoreve_11",
        "hol_88_commodoreve_11",
        "hol_8_commodoreve_11",
        "hon_18_nsx_05",
        "hon_33_lola_11",
        "hon_hpdrallyfit_10",
        "hyu_genesiscoupeforza_10",
        "hyu_genesiscoupermr_10",
        "hyu_velosterrmr_11",
        "jag_33_xkr_10",
        "lam_008_gallardo_11",
        "lam_diablogtr_99",
        "lam_sestoelemento_11",
        "lex_1_sc430_10",
        "lot_2eleven_09",
        "lot_evoratype124_10",
        "lot_exige240_06",
        "mas_15_mc12_05",
        "mas_granturismomc_10",
        "mas_mc12corsa_08",
        "mas_tipo61_60",
        "maz_16_b09_09",
        "maz_16_b09_10",
        "maz_55_787b_91",
        "maz_furai_08",
        "mcl_41_mclarenf1gtr_98",
        "mcl_43_mclarenf1gtr_97",
        "mcl_59_mp412c_11",
        "mer_1_cclass_11",
        "mer_35_slsamg_11",
        "mer_63_sauberc9_89",
        "mit_hks_06",
        "nis_12_gtr_10",
        "nis_12_skyline_03",
        "nis_23_gtr_08",
        "nis_24_gtr_08",
        "nis_32_r390gt1_98",
        "nis_3_fairladyz_03",
        "nis_3_gtr_08",
        "nis_46_fairladyz_05",
        "ope_5_astrav8_03",
        "pag_17_zondagr_03",
        "pag_huayra_12",
        "pag_zondar_10",
        "pan_050_abruzzi_11",
        "pan_11_lmp_03",
        "pan_51_esperante_05",
        "peu_10_908_11",
        "peu_207super2000_07",
        "peu_3_905evo_93",
        "peu_9_908_09",
        "por_045_gt3rsr_11",
        "por_16_rsspyder_08",
        "por_17_911gt3rsr_11",
        "por_17_962c_87",
        "por_23_911gt3cup_11",
        "por_26_gt1_98",
        "por_2_911gt3cup_08",
        "por_31_911gt3rsr_05",
        "por_54_911gt3cup_11",
        "por_66_911gt3cup_05",
        "por_7_rsspyder_08",
        "por_80_gt3rsr_07",
        "rad_sr8lm_10",
        "sal_2_s7_03",
        "sea_leonsupercup_07",
        "sub_77_impreza_03",
        "suz_1_sx4_11",
        "toy_25_sc430_08",
        "toy_3_gt1_99",
        "toy_6_sc430_08",
        "toy_6_supra_05",
        "vip_91_viper_13",
        "vip_93_viper_13",
    )
)

# Cars that wear no front plate (sports cars and exotics with no room for one): plan() skips the
# front end, the rear plate is placed as for any car.
NO_FRONT_PLATE = frozenset(
    (
        # bare before the 2026-12-27 rebuild only because their hosts had no plate there; the hosts they have now do (the user, the 599 GTO)
        "alf_8c_08",
        "alf_8cspider_10",
        "alf_gta_65",
        "alf_zagatotz3stradale_12",
        "ast_forzadb9_05",
        "aud_forzar8v10_10",  # Forza Motorsport 3's own editions wear none (the user, 2026-12-28)
        "aud_r8ultimate_10",
        "for_svtraptor_12",
        "ast_one77_10",
        "ast_v8vantage_77",
        "bmw_m3design_08",
        "bmw_m3gtr_05",
        "bmw_m3gts_10",
        "bmw_z4mcoupe_08",
        "bmw_z4sdrive28i_12",
        "bmw_z8_00",
        "bug_eb110ss_92",
        "fer_330p4_67",
        "fer_355berlinetta_94",
        "fer_355challenge_95",
        "fer_360_99",
        "fer_360challenge_03",
        "fer_458spider_12",
        "fer_599gto_11",
        "fer_california_09",
        "fer_enzo_02",
        "fer_f12_13",
        "fer_f430_04",
        "fer_gto_84",
        "lam_diablosv_97",
        "lam_miura_06",
        "lam_miurap400_67",
        "lot_elise_99",
        "mas_granturismo_08",
        "mas_granturismos_10",
        "maz_miata_94",
        "pag_zondac12_99",
        "pag_zondacinque_09",
        "ren_alpinea110_73",
        "spa_codatroncats_10",
        "toy_mrs_02",
        "mer_c63amg_12",  # the Black Series (the user, 2026-12-27)
        "chr_jeepgcsrt8_12",  # the Grand Cherokee SRT8 WK2 (the user, 2026-12-27)
        "aud_r8spyder_11",  # Hot Pursuit's (the user, 2026-12-27)
        "jag_etype_61",  # these four: the user, 2026-12-28
        "jag_xkrs_09",
        "jag_xkrs_12",
        "ren_clio_03",  # the V6
        "bmw_2002turbo_73",  # these nine: the user, 2026-12-27
        "bmw_m3e92_08",
        "bow_nemesisexr_12",
        "fia_131abarthstradale_80",
        "mer_g65amg_13",
        "mer_slk55amg_10",
        "mer_300slr_55",  # these six: the user, 2026-12-29
        "mer_cl65amg_10",
        "mer_e63amg_10",
        "mer_ml63amg_09",
        "mer_s65amg_12",
        "mer_slk55amg_12",
        "por_cayenne_09",
        "por_cayenne_12",
        "vau_monarovxr_05",
        "cit_ds3_11",  # both DS3s: the user, 2026-12-27
        "cit_ds3racing_11",
        "hon_civicsi_86",  # the 3rd gen Civic Si (the user, 2026-12-26)
        "mer_300sel_72",  # the user, 2026-12-25
        "acu_forzansx_05",
        "acu_nsx_05",
        "acu_nsx_97",
        "nis_forzafairladyz_03",
        "aud_ttrs_10",
        "aud_ttultimate_10",
        "bmw_x5_09",
        "cad_ctsv_04",
        "por_boxsters_03",
        "mas_mc12_04",
        # the user's checks, 2026-12-18
        "che_aveo5_09",
        "dod_srt4_03",
        "dod_srt4acr_05",
        "hyu_genesiscoupehks_10",
        "pon_gto_04",
        "pon_solstice_06",
        "pon_gto_68",
        "por_997gt2_08",
        "toy_mr2tomst020_95",
        "ah_3000_65",
        "ah_sprite_58",
        "alf_giuliatz2_65",
        "alf_montreal_70",
        "alf_spider_86",
        "amc_javelinamx_71",
        "asc_kz1r_12",
        "ast_db7zagato_03",
        "ast_dbr1_58",
        "ast_v12vantage_10",
        "ast_v12zagato_12",
        "ast_vanquish_01",
        "ast_vanquish_13",
        "ast_virage_12",
        "aud_r8plus_13",
        "aus_minicoopers_65",
        "aus_showcaseminicoopers_65",
        "ben_continentalgt_11",
        "ben_pmcontinental_11",
        "ber_mantide_10",
        "bmw_850csi_96",
        "bmw_e36m3_97",
        "bmw_m1_81",
        "bmw_m1design_81",
        "bmw_m5_09",
        "bmw_m5_12",
        "bmw_m5_95",
        "bmw_m5design_12",
        "bmw_m635csi_84",
        "bmw_m6_13",
        "bug_veyron_09",
        "bug_veyronss_11",
        "cad_ctsv_09",
        "cad_ctsvcoupe_11",
        "che_camaro35thanniversary_02",
        "che_camaroz28_70",
        "che_corvair_69",
        "che_corvettestingray_14",
        "che_corvettegrandsport_96",
        "che_corvettestingray_67",
        "che_corvettez06_06",
        "che_corvettezr1_09",
        "chr_300_12",
        "det_pantera_71",
        "dev_gtx_10",
        "dod_challenger392_12",
        "dod_chargerdaytona_69",
        "dod_durango_99",
        "dod_rampagechallenger_11",
        "dod_vipersrt10acr_08",
        "eae_speedster_12",
        "fer_250gt_60",
        "fer_250gtlusso_63",
        "fer_250gto_64",
        "fer_250testarossa_57",
        "fer_458challenge_11",
        "fer_512tr_91",
        "fer_512tr_hzn_91",
        "fer_575_02",
        "fer_599_06",
        "fer_612_04",
        "fer_dino246_69",
        "fer_f142_10",
        "fer_f151_11",
        "fer_f40_87",
        "fer_f430scuderia_07",
        "fer_f50_95",
        "fer_laferrari_13",
        "fia_puntoevosport_10",
        "for_coupe_40",
        "for_gt40_66",
        "for_gt_05",
        "for_gtx1_06",
        "for_lcesvtraptor_12",
        "for_mustangboss302_13",
        "for_mustangboss302_69",
        "for_mustangboss302_pza_13",
        "for_mustangmach1_71",
        "for_pinto_71",
        "for_rs500_87",
        "for_shelbygt500_10",
        "for_shelbygt500_13",
        "for_shelbygt500lce_13",
        "for_svtraptorhalo_12",
        "for_thunderbird_57",
        "gum_apolloenraged_12",
        "gum_apollos_10",
        "hen_venomgt_12",
        "hol_hsvgts_11",
        "hol_hsvw427_09",
        "hon_civicmugen_04",
        "hon_integramugen_02",
        "hon_nsxr_05",
        "hon_nsxr_92",
        "hon_nsxrgt_05",
        "hon_s2000_03",
        "hum_h1alpha_06",
        "hum_h1alphaopentop_06",
        "jag_dtype_56",
        "jag_xj220_93",
        "koe_agera_11",
        "koe_cc8_02",
        "koe_ccgt_08",
        "koe_ccx_06",
        "koe_ccxr_09",
        "lam_aventadorj_12",
        "lam_gallardo_05",
        "lam_gallardolp570_11",
        "lam_gallardolp570spyder_12",
        "lam_huracan_15",
        "lam_lp6704sv_10",
        "lam_lp7004_12",
        "lam_murcielago_05",
        "lam_murcielagolp640_07",
        "lam_reventon_08",
        "lam_reventonroadster_09",
        "lam_superleggera_07",
        "lam_veneno_13",
        "lan_037stradale_82",
        "lan_delta_92",
        "lan_deltas4_86",
        "lan_stratos_74",
        "lex_isf_09",
        "lex_lfa_10",
        "lex_lfanurburgring_12",
        "lot_carlton_89",
        "lot_elise111s_05",
        "lot_espritturbo_80",
        "lot_evora_09",
        "lot_evoras_11",
        "lot_exige240_06",
        "lot_exiges_12",
        "mas_300s_57",
        "mas_quattroporte_12",
        "maz_mx5sl_10",
        "maz_rx7spiritr_02",
        "maz_rx8mazdaspeed_04",
        "maz_rx8r3_11",
        "mcl_f1_93",
        "mcl_f1gt_97",
        "mcl_mp412c_11",
        "mcl_p1_13",
        "mer_c63amg_10",
        "mer_clkgtr_98",
        "mer_clkgtr_hzn_98",
        "mer_sl65amg_09",
        "mer_slr_05",
        "mer_slrstirlingmoss_10",
        "mer_slsamg_11",
        "min_clubman_11",
        "min_coopers_03",
        "min_coopers_11",
        "min_coupeconcept_10",
        "min_coupejcw_12",
        "min_johncooperworks_09",
        "mit_fto_98",
        "mit_lancerevoixmr_06",
        "mit_lancerevovigsr_99",
        "mit_lancerevoviiimr_04",
        "mit_lancerevoxgsr_08",
        "mit_lcelancerevoxgsr_08",
        "mos_mt900s_10",
        "mrc_cougareliminator_70",
        "nis_370z_10",
        "nis_fairlady432z_69",
        "nis_fairladyz_03",
        "nis_gtr_12",
        "nis_gtrspecv_10",
        "nis_leaf_11",
        "nis_micra_11",
        "nis_r390_98",
        "nis_r390_hzn_98",
        "nis_skyline2000gtr_71",
        "nis_skylinegtr_93",
        "nis_skylinegtrvspec_95",
        "nis_skylinegtrvspecii_02",
        "nis_skylineminesr32_93",
        "nis_skylineminesr34_02",
        "nis_topsecretsilvia_00",
        "nob_m600_10",
        "ope_speedster_04",
        "peu_107_11",
        "pon_solsticegxp_09",
        "por_550aspyder_56",
        "por_911gt2_12",
        "por_911gt2_95",
        "por_911turbo_82",
        "por_914_70",
        "por_944turbo_89",
        "por_959_87",
        "por_996gt3_04",
        "por_997gt3_07",
        "por_997gt3rs_07",
        "por_997turbo_07",
        "por_carreragt_03",
        "por_carrerars_73",
        "por_caymanr_12",
        "ren_5turbo_80",
        "ren_meganers250_10",
        "ros_q1_10",
        "ruf_ctr2_95",
        "ruf_rgt8_11",
        "ruf_rt12r_11",
        "ruf_rt12s_11",
        "sal_s281_00",
        "sal_s281_06",
        "sal_s331supercab_08",
        "sal_s5sraptor_10",
        "sal_s7_04",
        "sat_skyredline_07",
        "sci_frs_13",
        "sea_leoncupra_07",
        "sea_leoncuprar_03",
        "sea_leoncuprar_10",
        "she_1000_12",
        "she_cobra427_65",
        "she_cobradaytona_65",
        "she_gt500428cj_69",
        "she_gt500_07",
        "she_gt500kr_68",
        "she_series1_99",
        "spy_aileron_12",
        "spy_c8lm85_10",
        "ssc_ultimateaero_10",
        "sub_brz_13",
        "sub_impreza22b_98",
        "sub_s204_06",
        "sub_wrxsti_04",
        "sub_wrxsti_05",
        "sub_wrxsti_08",
        "sub_wrxsti_11",
        "tes_roadsters_11",
        "toy_2000gt_69",
        "toy_celicassi_03",
        "toy_celicast185_90",
        "toy_celicasupra_84",
        "toy_mr2gt_95",
        "toy_mr2sc_89",
        "toy_supra20gt_92",
        "toy_topsecretsupra_98",
        "tvr_cerbera_98",
        "tvr_sagaris_05",
        "tvr_tuscans_01",
        "ult_gtr_12",
        "vau_astra_12",
        "vau_vx220_04",
        "vip_viper_13",
        "vw_beetle_66",  # the 1200 and the 1500: the user, 2026-12-28
        "vw_beetle_68",
        "vw_corrado_95",
        "vw_golfgti_10",
        "vw_sciroccos_81",
        "wie_gtmf5_10",
        "wie_gtmf5_11",
    )
)


# Where a plate goes on cars the generator got wrong, by hand: media name (lower case) -> end ->
# {"height": plate centre above the ground in m (the real car's), "no_recess": True to skip the
# car's own recesses (a grille or lamp surround taken for a plate recess), "at": [s, y] the plate's
# centre across the car and up (the surface under it is read, as for the host-position fallback),
# "scale": the plate's size against the host's, "out": m further towards the viewer, "lean": True to tilt the plate with the surface
# under it instead of standing upright, "panel": "chassis" to give the plate the chassis' damage
# panel (the Veyron's whole rear is the chassis; its plate went with the host's rear bumper panel, which holds nothing else)}. See plate_placement().
# "at": the plate's centre, (across the car, height), in the Forza car's own space (m): plan() adds the placement's dy, so it holds on
# any host and in a host-free build (until 2026-12-26 it was in the space of the host the car had then: a plate over the F1's tail).
PLATE_PLACEMENT: dict = {
    # the same car in two games or liveries: the same place (the user, 2026-12-28)
    "ast_forzadb9_05": {"rear": {"at": [0.0, 0.5998]}},
    "aud_sportquattro_83": {"rear": {"at": [0.0, 0.5813]}},
    "bmw_m5_12": {"rear": {"at": [0.0, 0.6279], "scale": 1.04, "lean": True}},  # 0.27 m wide (the user, 2026-12-18)
    "bmw_m5design_12": {"rear": {"at": [0.0, 0.6279], "scale": 1.04, "lean": True}},
    "bmw_m6_10": {"front": {"at": [0.0, 0.3072], "lean": True}},
    "bmw_m6design_10": {"front": {"at": [0.0, 0.3072], "lean": True}},
    "bmw_z4mcoupe_08": {"rear": {"at": [0.0, 0.2834], "scale": 1.076, "lean": True}},
    "for_focusrs500_10": {"front": {"at": [0.0, 0.3139]}},
    "for_transit_11": {"front": {"at": [0.0, 0.3336], "lean": True}, "rear": {"at": [0.0, 0.6156], "lean": True}},
    "for_transitssv_11": {"front": {"at": [0.0, 0.3336], "lean": True}, "rear": {"at": [0.0, 0.6156], "lean": True}},
    "nis_fairladyz_03": {"rear": {"at": [0.0, 0.5186], "lean": True}},
    "nis_forzafairladyz_03": {"rear": {"at": [0.0, 0.5186], "lean": True}},
    "acu_tsx_10": {"front": {"at": [0.0, 0.1941]}},
    "alf_155_92": {"rear": {"at": [0.0, 0.6271]}},
    "alf_brerati_09": {"front": {"at": [0.0, 0.1396]}},
    "alf_giulietta_11": {"front": {"at": [0.0, 0.2285]}},
    "alf_mito_09": {"front": {"at": [0.0, 0.2489]}},
    "ast_db9_05": {"rear": {"at": [0.0, 0.5998]}},
    "ast_dbs_09": {"front": {"at": [0.0, 0.1944], "scale": 0.923}},
    "ast_v12zagato_12": {"rear": {"at": [0.0, 0.3751]}},
    "aud_lcesportquattro_83": {"rear": {"at": [0.0, 0.5813]}},
    "aud_rs2_95": {"front": {"at": [0.0, 0.3069], "scale": 0.916}},
    "bmw_135icoupe_09": {"front": {"at": [0.0, 0.2815], "scale": 0.855, "lean": True}},
    "bmw_e46m3_05": {"front": {"at": [0.0, 0.1384]}},
    "bmw_z4design_08": {"rear": {"at": [0.0, 0.2834], "scale": 1.076, "lean": True}},
    "bug_eb110ss_92": {"rear": {"at": [0.0, 0.5467], "scale": 0.91}},
    "bug_veyron_09": {"rear": {"panel": "chassis"}},
    "bug_veyronss_11": {"rear": {"panel": "chassis"}},
    "che_camaroz28_69": {"front": {"at": [0.0, 0.3192]}},
    "dod_challengersrt8392_12": {"front": {"at": [0.0, 0.3641]}, "rear": {"at": [0.0, 0.3915]}},
    "dod_challengersrt8_09": {"front": {"at": [0.0, 0.361]}, "rear": {"at": [0.0, 0.3884]}},
    "dod_rampagechallenger_11": {"rear": {"at": [0.0, 0.3812]}},
    "dod_chargersrt8_12": {"front": {"at": [0.0, 0.2211]}},
    "dod_lcechargersrt8_12": {"front": {"at": [0.0, 0.2211]}},
    "dod_ramsrt10_06": {"front": {"at": [0.0, 0.2045]}},
    "dod_vipersrt10acr_08": {"rear": {"at": [0.0, 0.6035], "lean": True}},
    "eag_talon_98": {"rear": {"at": [0.0, 0.2727], "scale": 0.764}},
    "fer_575_02": {"rear": {"at": [0.0, 0.2912]}},
    "fer_f430_04": {"rear": {"at": [0.0, 0.4186], "scale": 0.866, "lean": True}},
    "fer_f50_95": {"rear": {"at": [0.0, 0.2876]}},
    "for_fairlane_64": {"rear": {"at": [0.0, 0.4106]}},
    "for_focusrs_09": {"front": {"at": [0.0, 0.3139]}, "rear": {"at": [0.0, 0.653]}},
    "for_focusst_12": {"rear": {"at": [0.0, 0.6292]}},
    "for_mustangboss302_pza_13": {"rear": {"at": [0.0, 0.4525]}},
    "for_shelbygt500_10": {"front": {"at": [0.0, 0.327], "scale": 0.899}},
    "gmc_typhoon_93": {"rear": {"at": [0.0, 0.4791]}},
    "gum_apolloenraged_12": {"rear": {"at": [0.0, 0.7103], "scale": 0.953}},
    "hol_hsvgts_11": {"rear": {"at": [0.0, 0.7091]}},
    "hon_civicsi_86": {"front": {"at": [0.0, 0.2447]}},
    "hon_civictyper_07": {"rear": {"at": [0.0, 0.635]}},
    "hon_civictyper_97": {"front": {"at": [0.0, 0.2144]}},
    "hon_civictypermugen_10": {"rear": {"at": [0.0, 0.6517]}},
    "hon_fitsport_09": {"rear": {"at": [0.0, 0.6942]}},
    "hon_preludesir_00": {"front": {"at": [0.0, 0.2122], "scale": 0.901}},
    "hon_s2000_03": {"rear": {"at": [0.0, 0.2637]}},
    "hum_h1alpha_06": {"rear": {"at": [0.0, 0.6468], "scale": 0.949, "lean": True}},
    "hum_h1alphaopentop_06": {"rear": {"at": [0.0, 0.5412], "scale": 0.894, "lean": True}},
    "kia_ceed_11": {"front": {"at": [0.0, 0.2185], "scale": 0.923}},
    "koe_cc8_02": {"rear": {"at": [-0.02, 0.2291], "scale": 0.9, "lean": True}},
    "lam_countach_88": {"rear": {"at": [0.0, 0.3872], "lean": True}},
    "lam_reventonroadster_09": {"rear": {"at": [0.005, 0.5182], "scale": 0.915}},
    "lam_veneno_13": {"rear": {"at": [0.0, 0.5043], "scale": 0.899}},
    "lan_delta_92": {"rear": {"at": [0.0, 0.5836]}},
    "lex_gs350_13": {"front": {"at": [0.0, -0.1472], "scale": 0.852}, "rear": {"at": [0.0, 0.6052]}},
    "lot_cortina_66": {"rear": {"at": [0.0, 0.3473]}},
    "lot_exiges_12": {"rear": {"at": [0.0, 0.4254], "scale": 0.872, "lean": True}},
    "maz_familiamazdaspeed_01": {"front": {"at": [0.0, 0.2477]}},
    "maz_roadstermazdaspeed_01": {"rear": {"at": [0.0, 0.462]}},
    "maz_rx3_73": {"front": {"at": [0.0, 0.3033]}},
    "mcl_f1_93": {"rear": {"at": [0.0, 0.6195], "out": 0.045}},
    "mer_a200turbo_09": {"rear": {"at": [0.0, 0.5972]}},
    "mer_clkgtr_98": {"rear": {"at": [0.0, 0.5052]}},
    "mer_clkgtr_hzn_98": {"rear": {"at": [0.0, 0.5052]}},
    "mit_lancerevovigsr_99": {"rear": {"at": [0.0, 0.6476]}},
    "mrc_cougareliminator_70": {"rear": {"at": [0.0, 0.3152], "scale": 0.9}},
    "nis_240sx_94": {"rear": {"at": [0.0, 0.3004], "scale": 0.848}},
    "nis_r390_98": {"rear": {"at": [0.0, 0.4593], "scale": 0.8}},
    "nis_skyline2000gtr_71": {"rear": {"at": [0.0, 0.4232]}},
    "nis_skylineminesr34_02": {"rear": {"at": [0.0, 0.3238]}},
    "nis_topsecretsilvia_00": {"rear": {"at": [0.0, 0.3569]}},
    "peu_207rc_07": {"rear": {"at": [0.0, 0.5632]}},
    "peu_308gti_11": {"front": {"at": [0.0, 0.1043]}},
    # Hot Pursuit gives the concept none; the recess taken for its place is 22 cm wide
    "por_918concept_10": {"rear": {"at": [0.0, 0.475]}},
    # its flat strip is 10 cm high, which made the plate 20 cm wide (the user, 2026-12-28)
    "ren_clio197_07": {"front": {"at": [0.0, 0.3291]}},
    "ruf_rgt8_11": {"rear": {"at": [0.0, 0.2978]}},
    "saa_93aero_02": {"rear": {"at": [0.0, 0.5996]}},
    "saa_93turbox_08": {"rear": {"at": [0.0, 0.6502]}},
    "sub_legacyb4gt_10": {"rear": {"at": [0.0, 0.5943]}},
    "sub_s204_06": {"rear": {"at": [0.0, 0.2406]}},
    "toy_celicast205_94": {"front": {"at": [0.0, 0.2875]}},
    "toy_fjcruiser_12": {"front": {"at": [0.0, 0.1108], "scale": 1.038, "lean": True}},
    "toy_mr2sc_89": {"rear": {"at": [0.0, 0.5058], "lean": True}},
    "tvr_cerbera_98": {"rear": {"at": [0.0, 0.4784]}},
    "vau_corsavxr_09": {"front": {"at": [0.0, 0.2722], "scale": 0.901}},
    "vol_s60_11": {"rear": {"at": [0.0, 0.7008], "scale": 0.699}},
    "vw_corrado_95": {"rear": {"at": [-0.02, 0.5675], "scale": 0.898}},
    # into their recesses (the user, 2026-12-28)
    "vw_golfgti_06": {"rear": {"at": [0.0, 0.3592]}},
    "vw_pologti_11": {"front": {"at": [0.0, 0.3088], "scale": 0.9}, "rear": {"at": [0.0, 0.2675]}},
    "vw_sciroccogt_09": {"front": {"at": [0.0, 0.3741], "scale": 0.801}},
    "vw_type2_63": {"rear": {"at": [0.0, 0.6038], "scale": 0.777}},
}


def plate_placement(media: str) -> dict:
    return PLATE_PLACEMENT.get(media.lower(), {})


# Race cars (the game database's CarTypeID 3: the numbered cars, GT and touring cars) of games or packs the
# lists above predate also wear none, bar these (a tour bus; two cars that keep their rear plate).
RACE_TYPE_KEEP_PLATES = frozenset(("bus_tour_12", "gum_apolloenraged_12", "mer_clkgtr_hzn_98"))


def is_race_car(gamedb, media: str) -> bool:
    if not gamedb or media.lower() in RACE_TYPE_KEEP_PLATES:
        return False
    try:
        db = sqlite3.connect(f"file:{gamedb}?mode=ro", uri=True)
        try:
            row = db.execute("SELECT CarTypeID FROM Data_Car WHERE lower(MediaName) = lower(?)", (media,)).fetchone()
        finally:
            db.close()
    except sqlite3.Error:
        return False
    return bool(row and row[0] == 3)


def has_no_plates(media: str) -> bool:
    return media.lower() in NO_PLATES


def has_no_front_plate(media: str) -> bool:
    return media.lower() in NO_FRONT_PLATE


def without_forza_plates(sections) -> list:
    """Sections with their numberplate subsections removed (copies where needed)."""
    out = []
    for s in sections:
        if any(sub.material in FORZA_PLATE_TECHNIQUES for sub in s.subsections):
            s = copy.copy(s)
            s.subsections = [sub for sub in s.subsections if sub.material not in FORZA_PLATE_TECHNIQUES]
        out.append(s)
    return out


@dataclass(frozen=True)
class PlateMesh:
    """Synthesized DSF-native stride-32 plate geometry (zero donor MODL reads)."""

    end: str
    material: bytes
    atlas_texture: bytes
    stride: int
    vdcl: tuple[tuple[int, int, int], ...]
    vertex_count: int
    vertices: bytes
    indices: bytes
    positions: tuple[tuple[float, float, float], ...]
    normals: tuple[tuple[float, float, float], ...]
    uv0: tuple[tuple[float, float], ...]


def synthesize_plate_mesh(
    p: Plate,
    *,
    lod: int | None = None,
    exterior: bool = False,
    s9: tuple[int, int, int, int] = (0, 0, 0, 1),
    uv1: tuple[float, float] = PLATE_CLEAN_UV1,
    sky: float | None = None,
    crush_positions: list[tuple[float, float, float]] | None = None,
    material: bytes | None = None,
) -> PlateMesh:
    """Synthesize a DSF-native stride-32 plate vertex/index buffer directly from `Plate`
    using vanilla's exact shared paint material UID, PLATE_UV mapping, outward normals,
    and VDCL layout — with zero reads from any donor host MODL.

    Vertices are emitted in row-major viewer order ``[TL, (TM,) TR, BL, (BM,) BR]``
    (matching ``PlateMesh.positions``, not ``Plate.corners()`` which uses perimeter
    order ``[TL, TR, BR, BL]``). When ``crush_positions`` is supplied, it must use
    that same row-major vertex order."""
    import struct

    from dsfforza.convert.forza2dsf.vertices import encode_vertices_batch

    u0, v0, u1, v1 = PLATE_UV
    w, h = p.size
    columns = [(-w / 2, u0, -1), (w / 2, u1, 1)]
    if p.bend:
        columns.insert(1, (0.0, (u0 + u1) / 2, 0))
    positions: list[tuple[float, float, float]] = []
    normals: list[tuple[float, float, float]] = []
    uv0_list: list[tuple[float, float]] = []
    for dy, v in ((h / 2, v0), (-h / 2, v1)):
        for ds, u, side in columns:
            positions.append(p.point(ds, dy, lod))
            normals.append(p.normal(side))
            uv0_list.append((u, v))
    n_verts = len(positions)
    idx: list[int] = []
    n_cols = len(columns)
    for c in range(n_cols - 1):
        tl, tr, bl, br = c, c + 1, n_cols + c, n_cols + c + 1
        idx += [tl, bl, br, tl, br, tr]
    sky_val = STANDARD_PLATE_SKY if sky is None else float(sky)
    s9_bytes = bytes(s9)
    if len(s9_bytes) != 4:
        raise ValueError(f"s9 must be 4 uint8 values, got {s9!r}")
    raw_verts = bytearray(
        encode_vertices_batch(
            PLATE_STRIDE,
            positions,
            uv0_list,
            [uv1] * n_verts,
            normals,
            [s9_bytes] * n_verts,
            [sky_val] * n_verts,
        )
    )
    if crush_positions is not None:
        if len(crush_positions) != n_verts:
            raise ValueError(f"crush_positions length {len(crush_positions)} != {n_verts}")
        for i, cp in enumerate(crush_positions):
            struct.pack_into("<4e", raw_verts, i * PLATE_STRIDE + 24, cp[0], cp[1], cp[2], 1.0)
    mat_uid = material if material is not None else (PLATE_MATERIAL_EXTERIOR if exterior else PLATE_MATERIAL_FULL)
    return PlateMesh(
        end=p.end,
        material=mat_uid,
        atlas_texture=PLATE_ATLAS_TEXTURE,
        stride=PLATE_STRIDE,
        vdcl=PLATE_VDCL,
        vertex_count=n_verts,
        vertices=bytes(raw_verts),
        indices=struct.pack(f"<{len(idx)}H", *idx),
        positions=tuple(positions),
        normals=tuple(normals),
        uv0=tuple(uv0_list),
    )


def apply(
    car,
    place,
    ground: float,
    host: HostPlates | None = None,
    log=print,
    *,
    planning_body=None,
    skip_ends=(),
    placement=None,
):
    """(new body section list, PlatePlan): Forza plate quads replaced by DSF plates.
    When `host` is None, uses `standard_plates()` with zero donor MODL reads. skip_ends, placement (the SFPD fork):
    the ends that get no plate (has_no_front_plate) and the hand placements (plate_placement)."""
    lods = sorted({sub.lod for s in car.body for sub in s.subsections if sub.lod > 0})
    locators = getattr(getattr(car, "scene", None), "plate_locators", ())
    pp = plan(
        car.body if planning_body is None else planning_body,
        place,
        ground,
        host,
        lods,
        log=log,
        skip_ends=skip_ends,
        placement=placement,
        plate_locators=locators,
    )
    version = car.body[0].version if car.body else 3
    new = [to_forza(s, place) for s in pp.sections(version, lods)]
    body = (without_forza_plates(car.body) if pp.plates else list(car.body)) + new
    for p in pp.plates:
        log(
            f"plates: {p.end} {p.source} on {p.surface}, {p.size[0]:.3f} x {p.size[1]:.3f} m at "
            f"s {p.centre[0]:+.3f} y {p.centre[1]:+.3f}, tilt {p.tilt:+.2f}"
            + (f", bend {p.bend:.2f}" if p.bend else "")
            + (f" ({p.note})" if p.note else "")
        )
    return body, pp


# --- CLI ------------------------------------------------------------------------------------


def _debug_png(car_body, place, ground, pp: PlatePlan, path: Path) -> None:
    from dsfforza.formats import vehicle_mesh as vm

    tris = body_triangles(car_body, 1, place)
    xs = [abs(p[0]) for t, *_ in tris for p in t]
    hw = min(0.9, max(xs) + 0.02)
    zs = [p[2] for t, *_ in tris for p in t]
    z_mid = (max(zs) + min(zs)) / 2
    tiles = []
    colours = {1: (0.85, 0.3, 0.3), 2: (0.35, 0.35, 0.4), 3: (0.4, 0.6, 0.85), 4: (0.95, 0.8, 0.2), 5: (0.2, 0.2, 0.2)}
    for end in ("rear", "front"):
        part = [t for t in tris if (sum(p[2] for p in t[0]) / 3 > z_mid) == (end == "front")]
        dm = depth_map(part, end, (-hw, hw), (ground + 0.05, ground + 1.6))
        d = dm.depth.copy()
        fin = np.isfinite(d)
        lo, hi = (np.percentile(d[fin], 2), np.percentile(d[fin], 98)) if fin.any() else (0, 1)
        g = np.where(fin, 1 - (np.where(fin, d, hi) - lo) / (hi - lo + 1e-9), 0)
        gy, gx = np.gradient(np.where(fin, d, hi))
        shade = np.clip(0.6 + 30 * (gx - gy), 0, 1)
        rgb = np.zeros(d.shape + (3,))
        for k, c in colours.items():
            rgb[dm.cls == k] = c
        rgb *= (shade * (0.5 + 0.5 * np.clip(g, 0, 1)))[..., None]
        for p in pp.plates:
            if p.end != end:
                continue
            r0, r1 = int(dm.row(p.centre[1] + p.size[1] / 2)), int(dm.row(p.centre[1] - p.size[1] / 2))
            c0, c1 = int(dm.col(p.centre[0] - p.size[0] / 2)), int(dm.col(p.centre[0] + p.size[0] / 2))
            r0, r1 = max(r0, 0), min(r1, d.shape[0] - 1)
            c0, c1 = max(c0, 0), min(c1, d.shape[1] - 1)
            if r0 > r1 or c0 > c1:
                continue
            rgb[r0 : r1 + 1, c0 : c1 + 1] = (0.95, 0.6, 0.15)
            rgb[r0, c0 : c1 + 1] = rgb[r1, c0 : c1 + 1] = (0, 1, 0)
        tiles.append((np.clip(rgb, 0, 1) * 255).astype(np.uint8))
    img = np.kron(np.concatenate(tiles, axis=1), np.ones((2, 2, 1), np.uint8))
    vm.write_png(path, img.shape[1], img.shape[0], bytearray(img.tobytes()))


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="cmd", required=True)
    h = sub.add_parser("host", help="a vanilla vehicle's plates")
    h.add_argument("archive", type=Path)
    h.add_argument("--id", type=int, action="append", required=True)
    p = sub.add_parser("plan", help="where a Forza car's plates go on a host or host-free")
    p.add_argument("car", type=Path, help="extracted car folder (out/cache/<game>/<media>)")
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--host", type=int, default=None)
    mode.add_argument("--host-free", action="store_true", help="use standard DSF plates with zero donor MODL reads")
    p.add_argument("--dsf", type=Path, default=None, help="vanilla dngvehicles.sp (default: from $DSF_GAME_DIR)")
    p.add_argument("--png", type=Path, help="depth maps of both ends with the plates")
    p.add_argument("--raw", action="store_true", help="the Forza sections as loaded (no cut-outs, no trim artwork)")
    args = parser.parse_args(argv)
    from dsfforza.formats import upvh as upvh_mod
    from dsfforza.formats.chnk import read_chunk
    from dsfforza.game import game_paths

    if args.cmd == "host":
        path = game_paths.vanilla(args.archive, quiet=True)
        with path.open("rb") as stream:
            root = read_chunk(stream, 0)
            for spool_id in args.id:
                hp = host_plates(stream, upvh_mod.entries_for(stream, root.entries, spool_id, None)[0])
                print(
                    spool_id,
                    {
                        e: (
                            tuple(round(c, 3) for c in q.centre),
                            tuple(round(c, 3) for c in q.size),
                            q.pair,
                            q.triangles,
                            round(q.tilt, 2),
                        )
                        for e, q in hp.plates.items()
                    },
                )
        return
    from dsfforza.convert import forza2dsf
    from dsfforza.formats.vehicle_mesh import child, payload

    car = forza2dsf.load_car(args.car, args.car.name)
    dims = forza2dsf.car_dims(car)
    if not args.raw:
        # As forza2dsf.convert: alpha cut-outs and trim artwork are split off before
        # the plates are placed, and the plates see their subsections.
        import dataclasses

        from dsfforza.convert import decals

        opts = forza2dsf.ConvertOptions()
        lods = set(opts.lods.values()) | {opts.shadow_lod, opts.exterior_lod}
        body, _, _ = decals.prepare_body(car, lods, for_plates=True)
        car = dataclasses.replace(car, body=body)
    if args.host_free:
        place = forza2dsf.Placement(dy=dims.ride_height, dz=dims.mid_z)
        ground = 0.0
        hp = None
    else:
        path = game_paths.vanilla(args.dsf, quiet=True)
        with path.open("rb") as stream:
            root = read_chunk(stream, 0)
            kinds = upvh_mod.entries_for(stream, root.entries, args.host, None)
            full, exterior = kinds[0], kinds[2]
            hw = forza2dsf.host_wheels(
                payload(stream, child(child(full, "NONR"), "UPVH")),
                payload(stream, child(child(full, "NONR"), "MODL")),
                payload(stream, child(child(exterior, "NONR"), "MODL")),
            )
            hp = host_plates(stream, full)
        place = forza2dsf.Placement(dy=hw.hub_y - dims.radius + dims.ride_height, dz=hw.axle_mid + dims.mid_z)
        ground = hw.hub_y - dims.radius
    _body, pp = apply(car, place, ground, hp)
    import json

    print(json.dumps(pp.report, indent=1))
    if args.png:
        _debug_png(car.body, place, ground, pp, args.png)
        print(f"wrote {args.png}")


if __name__ == "__main__":
    sys.exit(main())
