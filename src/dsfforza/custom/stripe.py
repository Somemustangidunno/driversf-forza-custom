"""The Balboni's white centre stripe on DSF's own LP 560-4 model (a cloned VEHC): the paint triangles facing up are clipped to a
band around x = 0, lifted off the paint and added as new trim submodels (the shared atlas's white block: DSF's paint samples a
shared texture, so a stripe can't be painted on). Each new submodel goes into the same MODL part and LOD as the paint it covers,
so it moves, crushes and falls off with that panel. New SBMCs, buffer dependencies and MDID as chassis_variants.fill_entry adds
them; vertices appended to the trim submodels' own vertex buffer, indices to their index buffer.
"""

from __future__ import annotations

import copy
import struct

import numpy as np

from dsfforza.build import clone_vehicle
from dsfforza.convert import chassis_variants as cv
from dsfforza.convert import dsf_common as dc
from dsfforza.convert.dsf_materials import SHARED_ATLAS
from dsfforza.formats import vehicle_mesh as vm
from dsfforza.formats.chnk import child

# (paint, the trim drawn instead) per entry: the full entry's shared materials, the exterior entry's own pair (same atlas, 00122b73)
PAIRS = {dc.PAINT: dc.TRIM, bytes.fromhex("10122b9653b14e2a"): bytes.fromhex("10122b9753b14e2a")}
GLASS = {dc.GLASS, bytes.fromhex("10122b9953b14e2a")}  # the full entry's shared glass, the exterior's own
WHITE_UV = (0.030, 0.045)  # the white block at the shared atlas's top left (u 0.004..0.057, v 0.008..0.086)
HALF_WIDTH = 0.17  # m: the user's reference picture (2026-12-25): 34 cm on the bonnet, the badge on it
ACCENT_WIDTH = (
    0.055  # m: the band along the stripe's left edge (the driver's side) in its own colour, 48 of 303 px there
)
BADGE_REACH = (-0.004, 0.006)  # m over the paint: a badge on the bonnet (this one lies 0.6 to 2.2 mm over it)
BADGE_HALF, BADGE_RISE = (
    0.05,
    0.0035,
)  # m: how far from the centre line it reaches; how much it is raised, onto the stripe
LIFT = 0.002  # m off the paint
FACING_UP = 0.3  # face normal y above this: bonnet, roof, engine cover, the bumpers' tops
SEEN_GLASS: set = (
    set()
)  # glass cells of the entries already striped (same car space): gallardo.py stripes the full entry first
UNIT = 4096  # positions are int16 in 1/4096 m
MIN_HEIGHT = 0.25  # m above the entry's lowest paint
CELL = 0.04  # m: the outer-surface map's cells
OUTER = 0.04  # m: a stripe triangle this far below the outer surface is under something


# The shared atlas both paint materials sample (00122b73, dsf_materials.plate_sources): its blue channel is the paint mask, 255 where the
# car's colour shows (bonnet, roof, deck) and 0 where the paint shader draws a dark detail (the engine cover's vent).
PAINT_MASK = 200
DARK_MASK = 60
_ATLAS: list = []


def begin(atlas) -> None:
    """Before a car: the atlas (width, height, RGBA bytes), and no glass seen yet."""
    w, h, rgba = atlas
    _ATLAS[:] = [np.frombuffer(rgba, np.uint8).reshape(h, w, 4)]
    SEEN_GLASS.clear()


def _mask(uv) -> int:
    img = _ATLAS[0]
    h, w = img.shape[:2]
    return int(img[int(np.clip(uv[1] * h, 0, h - 1)), int(np.clip(uv[0] * w, 0, w - 1)), 2])


def _body_colour(uv) -> bool:
    return _mask(uv) >= PAINT_MASK


def accent_material(stream, template, uid: bytes, *, lod1: bool):
    """A MACO that draws the chosen paint's stripe colour (paint.stripe_slot) under the paint's own clear coat: FORZA_Decal on live body
    paint, without the paint blended in (the shared atlas packs grey, gloss and paint mask, no colour)."""
    from dsfforza.convert import decals

    flat = decals.Spec(-1.0, (1.0, 1.0, 0.0, 1.0), (0.0, 1.0, 0.0, 0.0), (1.0, 1.0, 1.0, 0.0))
    return decals._maco(stream, template, uid, "stripe_accent", SHARED_ATLAS, flat, lod1)


def _raise_badge(stream, sbbh, vbs, ibs, layout, paint) -> set:
    """The bonnet's badge raised onto the stripe (it was hidden under it, then the stripe left a hole for it: the user, 2026-12-18 and
    2026-12-26). Returns the badge's triangles as (submodel UID, triangle number)."""
    solid, others = [], []
    for uid, d in sbbh.items():
        if d[8:16] in GLASS:
            continue
        _, _, stride, offs, _ = layout(d[16:24])
        raw = _read(stream, child(vbs[d[16:24]], "VXDT"))
        points = np.frombuffer(raw, "<i2").reshape(-1, stride // 2)[:, :3] / UNIT
        first, count = struct.unpack_from("<II", d, 0x38)
        tri = np.frombuffer(_read(stream, child(ibs[d[0x30:0x38]], "IXDT")), "<u2", count, first * 2).astype(np.int64)
        tri = tri.reshape(-1, 3) + struct.unpack_from("<I", d, 0x20)[0]
        (solid if d[8:16] == paint else others).append((uid, d[16:24], tri, points[tri], offs))
    base = np.concatenate([p for *_, p, _ in solid])
    a, b, c = base[:, 0], base[:, 1], base[:, 2]
    det = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2])
    front = base[..., 2].max() - 0.6
    badge, moved = set(), {}
    for uid, vb, tri, corners, offs in others:
        normal = np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0])
        normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-9)
        near = (np.abs(corners[..., 0]).max(1) < BADGE_HALF) & (corners[..., 2].min(1) > front)
        for k in np.flatnonzero(near & (np.abs(normal[:, 1]) > 0.2)):
            x, y, z = corners[k].mean(0)
            with np.errstate(divide="ignore", invalid="ignore"):
                u = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / det
                v = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / det
            on = (u >= 0) & (v >= 0) & (u + v <= 1)
            if not on.any():
                continue
            height = (u * a[:, 1] + v * b[:, 1] + (1 - u - v) * c[:, 1])[on].max()
            if BADGE_REACH[0] < y - height < BADGE_REACH[1]:
                badge.add((uid, int(k)))
                moved.setdefault(vb, (offs, {}))[1].update(
                    dict.fromkeys(tri[k].tolist(), normal[k] * np.sign(normal[k][1]))
                )
    for vb, (offs, verts) in moved.items():
        _, _, stride, _, _ = layout(vb)
        leaf = child(vbs[vb], "VXDT")
        data = bytearray(_read(stream, leaf))
        for i, n in verts.items():
            at = i * stride
            pos = np.array(struct.unpack_from("<3h", data, at)) + np.round(n * BADGE_RISE * UNIT).astype(int)
            struct.pack_into("<3h", data, at, *(int(q) for q in pos))
            if 12 in offs:  # the crushed position (absolute, f16 m)
                crushed = np.array(struct.unpack_from("<3e", data, at + offs[12])) + n * BADGE_RISE
                struct.pack_into("<3e", data, at + offs[12], *(float(q) for q in crushed))
        leaf.payload = bytes(data)
    return badge


def _read(stream, e):
    return clone_vehicle.read_leaf(stream, e)


def _clip(poly, sign: float, limit: float, axis: int = 0):
    """Sutherland-Hodgman against sign * (x, or the `axis`) <= limit; poly: list of (pos float[3], source vertex index)."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ina, inb = sign * a[0][axis] <= limit, sign * b[0][axis] <= limit
        if ina:
            out.append(a)
        if ina != inb:
            t = (limit - sign * a[0][axis]) / (sign * (b[0][axis] - a[0][axis]))
            pos = a[0] + t * (b[0] - a[0])
            out.append((pos, a[1] if t < 0.5 else b[1]))  # attributes from the nearer corner
    return out


def _shows(clear, top, poly) -> bool:
    """Whether the middle of a piece of paint (within the band) is the car's colour on the outer surface."""
    if len(poly) < 3:
        return False
    cen = np.mean([p[0] for p in poly], axis=0)
    cell = (int(np.floor(cen[0] / CELL)), int(np.floor(cen[2] / CELL)))
    return cell in clear and cen[1] >= top[cell][0] - OUTER


def add_stripe(stream, vehc, new_uid, half_width: float = HALF_WIDTH, skip_z=(), accent=None) -> int:
    """Adds the stripe to one entry; returns the stripe triangles added. `accent`: (MACO template, lod1) for the band in the paint's own stripe colour."""
    drsp = child(child(vehc, "MDXN"), "DRSP")
    modl_entry = child(child(vehc, "NONR"), "MODL")
    modl = _read(stream, modl_entry)
    parts = cv._parts_lods(modl)
    sbmc, vbs, ibs = {}, {}, {}
    for e in drsp.children:
        if e.tag == "SBMC":
            sbmc[_read(stream, child(e, "SBBH"))[:8]] = e
        elif e.tag == "VXCK":
            hd = _read(stream, child(e, "VXHD"))
            vbs[hd[:8]] = e
        elif e.tag == "IXCK":
            ibs[_read(stream, child(e, "IXHD"))[:8]] = e
    sbbh = {u: _read(stream, child(e, "SBBH")) for u, e in sbmc.items()}
    paint = next((p for p in PAIRS if any(d[8:16] == p for d in sbbh.values())), None)
    if paint is None:
        return 0
    trim = PAIRS[paint]
    template_uid = next(u for u, d in sbbh.items() if d[8:16] == trim)
    t_d = sbbh[template_uid]
    t_vb, t_ib = t_d[16:24], t_d[0x30:0x38]

    def layout(vb_uid):
        e = vbs[vb_uid]
        hd = _read(stream, child(e, "VXHD"))
        count, stride = struct.unpack_from("<II", hd, 8)
        els = vm.parse_vdcl(_read(stream, child(e, "VDCL")))
        offs, size = {}, {}
        o = 0
        for x in els:  # VDCL order = byte order (offsets as vehicle_mesh lays them out)
            n = x.components * vm.COMPONENT_TYPES[x.type][1]
            offs[x.semantic], size[x.semantic] = o, n
            o += n
        return e, count, stride, offs, size

    badge = _raise_badge(stream, sbbh, vbs, ibs, layout, paint)
    t_e, t_count, t_stride, t_offs, t_size = layout(t_vb)
    t_data = bytearray(_read(stream, child(t_e, "VXDT")))
    ib_e = ibs[t_ib]
    ib_data = bytearray(_read(stream, child(ib_e, "IXDT")))
    white = struct.pack("<2e", *WHITE_UV)
    # the lowest paint of the entry: the stripe stays MIN_HEIGHT above it (not on the splitter under the front intake)
    floor = (
        min(
            np.frombuffer(_read(stream, child(vbs[d[16:24]], "VXDT")), "<i2")
            .reshape(-1, layout(d[16:24])[2] // 2)[:, 1]
            .min()
            for d in sbbh.values()
            if d[8:16] == paint
        )
        / UNIT
    )
    # the outer surface over the band: per CELL x CELL cell (x, z) the highest up-facing point of any material (glass too), so the
    # engine bay's paint under the engine cover glass gets no stripe
    top = {}  # cell -> (height, the top surface is this entry's paint)
    glass = set(
        SEEN_GLASS
    )  # cells with glass at any height (the engine cover's and rear window's footprint); with the entries
    # done before (the interior entry, the cockpit shell drawn through the windows, has no glass of its own)
    for uid, d in sbbh.items():
        is_paint = d[8:16] == paint
        is_glass = d[8:16] in GLASS
        _, _, st, _, _ = layout(d[16:24])
        raw = _read(stream, child(vbs[d[16:24]], "VXDT"))
        vd = np.frombuffer(raw, "<i2").reshape(-1, st // 2)[:, :3] / UNIT
        uv_off = layout(d[16:24])[3].get(8)
        b0 = struct.unpack_from("<I", d, 0x20)[0]
        f0, c0 = struct.unpack_from("<II", d, 0x38)
        tri = (
            np.frombuffer(_read(stream, child(ibs[d[0x30:0x38]], "IXDT")), "<u2", c0, f0 * 2)
            .astype(np.int64)
            .reshape(-1, 3)
            + b0
        )
        for number, t in enumerate(tri):
            if (uid, number) in badge:
                continue  # the stripe runs under it
            a, b, c = vd[t[0]], vd[t[1]], vd[t[2]]
            mask = (
                _mask(np.mean([struct.unpack_from("<2e", raw, int(i) * st + uv_off) for i in t], axis=0))
                if is_paint and uv_off is not None
                else 0
            )
            body = is_paint and mask >= PAINT_MASK
            dark = (
                is_paint and uv_off is not None and mask < DARK_MASK
            )  # the vent's mask is 0; shut lines and edges sit between
            xs = (a[0], b[0], c[0])
            if min(xs) > half_width + CELL or max(xs) < -half_width - CELL:
                continue  # wholly to one side of the band (a big triangle can span it with its corners outside)
            n = int(
                min(
                    60,
                    max(
                        4,
                        np.ceil(max(np.linalg.norm(b - a), np.linalg.norm(c - a), np.linalg.norm(c - b)) / (CELL / 3)),
                    ),
                )
            )
            for u, v in (
                (u, v) for u in np.linspace(0, 1, n + 1) for v in np.linspace(0, 1, n + 1) if u + v <= 1
            ):  # a sample every third of a cell
                q = a + u * (b - a) + v * (c - a)
                key = (int(np.floor(q[0] / CELL)), int(np.floor(q[2] / CELL)))
                if is_glass:
                    glass.add(key)
                if q[1] > top.get(key, (-9, False))[0]:
                    top[key] = (q[1], body, dark)
    # cells whose top is paint with paint all round them (CELL of margin): not the badge, the wipers, the windscreen's or the
    # engine glass's edges (the user, 2026-12-18: only where the car's colour is)
    SEEN_GLASS.update(glass)
    # broad dark details on top (the engine cover's vent; not the shut lines, a cell wide): eroded once, so thin lines drop, and
    # widened by two cells, so the stripe stops short of them
    dark_top = {k for k, v in top.items() if v[2]}
    core = {
        k for k in dark_top if all((k[0] + dx, k[1] + dz) in dark_top for dx, dz in ((1, 0), (-1, 0), (0, 1), (0, -1)))
    }
    glass |= {(k[0] + dx, k[1] + dz) for k in core for dx in range(-1, 2) for dz in range(-1, 2)}
    clear = {
        k
        for k, (_, ok, _d) in top.items()
        if ok
        and all(
            top.get((k[0] + dx, k[1] + dz), (0, True))[1] and (k[0] + dx, k[1] + dz) not in glass
            for dx in (-1, 0, 1)
            for dz in (-1, 0, 1)
        )
    }
    # the front bumper has no stripe (the reference picture: it ends at the bonnet's edge): the panel of the foremost paint on the
    # centre line, by the panel index every vertex carries (TEXCOORD1.x)
    foremost, bumper = -9.0, None
    for d in sbbh.values():
        if d[8:16] != paint:
            continue
        _, _, st, offs, _ = layout(d[16:24])
        raw = _read(stream, child(vbs[d[16:24]], "VXDT"))
        first, count = struct.unpack_from("<II", d, 0x38)
        used = np.unique(np.frombuffer(_read(stream, child(ibs[d[0x30:0x38]], "IXDT")), "<u2", count, first * 2))
        for i in used.astype(int) + struct.unpack_from("<I", d, 0x20)[0]:
            x, y, z = struct.unpack_from("<3h", raw, int(i) * st)
            if abs(x) < half_width * UNIT and y / UNIT > floor + MIN_HEIGHT and z > foremost:
                foremost, bumper = z, raw[int(i) * st + offs[9]]
    added_tris = 0
    new_sbmc, new_lods = [], {}
    bands = [(-half_width, half_width, trim)]
    maco = None
    if accent:
        accent_uid = new_uid()
        maco = accent_material(stream, accent[0], accent_uid, lod1=accent[1])
        # the driver's side, x > 0 (as the reference picture has it)
        bands = [(-half_width, half_width - ACCENT_WIDTH, trim), (half_width - ACCENT_WIDTH, half_width, accent_uid)]
    for pi, lods in enumerate(parts):
        for li, (_, uids, extras) in enumerate(lods):
            for uid, extra in zip(list(uids), list(extras)):
                d = sbbh.get(uid)
                if d is None or d[8:16] != paint:
                    continue
                s_e, _, s_stride, s_offs, s_size = layout(d[16:24])
                s_data = _read(stream, child(s_e, "VXDT"))
                base = struct.unpack_from("<I", d, 0x20)[0]
                first, count = struct.unpack_from("<II", d, 0x38)
                idx = (
                    np.frombuffer(_read(stream, child(ibs[d[0x30:0x38]], "IXDT")), "<u2", count, first * 2)
                    .astype(np.int64)
                    .reshape(-1, 3)
                    + base
                )
                strips = [([], []) for _ in bands]
                lift = {}  # paint corner (raw position) -> the sum of its triangles' upward normals: neighbours rise together, no gaps
                for tri in idx:
                    raw = [struct.unpack_from("<3h", s_data, int(i) * s_stride) for i in tri]
                    n = np.cross(np.subtract(raw[1], raw[0]), np.subtract(raw[2], raw[0])).astype(float)
                    for q in raw:
                        lift[q] = lift.get(q, 0) + (n if n[1] >= 0 else -n)
                for tri in idx:
                    pos = [np.array(struct.unpack_from("<3h", s_data, i * s_stride), float) / UNIT for i in tri]
                    n = np.cross(pos[1] - pos[0], pos[2] - pos[0])
                    ln = np.linalg.norm(n)
                    if ln < 1e-12:
                        continue
                    n /= ln
                    if abs(n[1]) < FACING_UP or (pos[0][1] + pos[1][1] + pos[2][1]) / 3 < floor + MIN_HEIGHT:
                        continue
                    if 8 in s_offs and not _body_colour(
                        np.mean([struct.unpack_from("<2e", s_data, int(i) * s_stride + s_offs[8]) for i in tri], axis=0)
                    ):
                        continue  # a detail the paint shader draws dark, not the car's colour
                    cen = (pos[0] + pos[1] + pos[2]) / 3
                    if cen[2] > 0 and s_data[int(tri[0]) * s_stride + s_offs[9]] == bumper:
                        continue
                    if any(lo <= cen[2] <= hi for lo, hi in skip_z):
                        continue  # a span set by hand (the engine cover's vent)
                    poly = []
                    for k in range(3):
                        up = lift[tuple(int(round(q * UNIT)) for q in pos[k])]
                        poly.append((pos[k] + up / max(np.linalg.norm(up), 1e-9) * LIFT, int(tri[k])))
                    if all(abs(p[0][0]) > half_width for p in poly) and (
                        all(p[0][0] > 0 for p in poly) or all(p[0][0] < 0 for p in poly)
                    ):
                        continue
                    middle = _clip(_clip(poly, 1.0, half_width), -1.0, half_width)
                    pieces = [poly]
                    if not _shows(
                        clear, top, middle
                    ):  # partly under another surface or at an edge: the rows of it that show
                        rows = np.arange(np.floor(min(p[0][2] for p in poly) / CELL), max(p[0][2] for p in poly) / CELL)
                        cut = [_clip(_clip(poly, -1.0, -r * CELL, 2), 1.0, (r + 1) * CELL, 2) for r in rows]
                        pieces = [
                            q
                            for q in cut
                            if len(q) >= 3 and _shows(clear, top, _clip(_clip(q, 1.0, half_width), -1.0, half_width))
                        ]
                        if len(pieces) == sum(
                            len(_clip(_clip(q, 1.0, half_width), -1.0, half_width)) >= 3 for q in cut
                        ):
                            pieces = [poly]  # every row shows: whole, without seams between the rows
                    for whole in pieces:
                        for (low, high, _), (verts, tris) in zip(bands, strips, strict=True):
                            poly = _clip(_clip(whole, 1.0, high), -1.0, -low)
                            if len(poly) < 3:
                                continue
                            start = len(verts)
                            for p, src in poly:
                                q = np.round(p * UNIT).astype(int)
                                v = bytearray(t_stride)
                                w = s_data[src * s_stride + 6 : src * s_stride + 8]
                                v[0:8] = struct.pack("<3h", *q) + w
                                for sem, off in t_offs.items():
                                    if sem in (0,):
                                        continue
                                    if sem == 8:
                                        v[off : off + 4] = white
                                        if t_size[8] > 4 and 8 in s_offs and s_size[8] > 4:
                                            v[off + 4 : off + t_size[8]] = s_data[
                                                src * s_stride + s_offs[8] + 4 : src * s_stride + s_offs[8] + t_size[8]
                                            ]
                                    elif sem in s_offs and s_size[sem] == t_size[sem]:
                                        v[off : off + t_size[sem]] = s_data[
                                            src * s_stride + s_offs[sem] : src * s_stride + s_offs[sem] + t_size[sem]
                                        ]
                                verts.append(bytes(v))
                            for k in range(1, len(poly) - 1):
                                tris.append((start, start + k, start + k + 1))
                for (_, _, material), (verts, tris) in zip(bands, strips, strict=True):
                    if not tris:
                        continue
                    vbase = t_count + 0
                    if vbase + len(verts) > 65535 + t_count and len(verts) > 65535:
                        raise ValueError("stripe too large for u16 indices")
                    t_data += b"".join(verts)
                    first_new = len(ib_data) // 2
                    ib_data += np.array(tris, "<u2").tobytes()
                    fresh = new_uid()
                    e = copy.deepcopy(sbmc[template_uid])
                    nd = bytearray(t_d)
                    nd[0:8] = fresh
                    nd[8:16] = material
                    struct.pack_into("<I", nd, 0x20, vbase)
                    struct.pack_into("<II", nd, 0x38, first_new, len(tris) * 3)
                    child(e, "SBBH").payload = bytes(nd)
                    new_sbmc.append(e)
                    new_lods.setdefault((pi, li), []).append((fresh, extra))
                    t_count += len(verts)
                    added_tris += len(tris)
    if not added_tris:
        return 0
    # vertex and index buffers
    hd_e = child(t_e, "VXHD")
    hd = bytearray(_read(stream, hd_e))
    struct.pack_into("<I", hd, 8, t_count)
    hd_e.payload = bytes(hd)
    child(t_e, "VXDT").payload = bytes(t_data)
    ihd_e = child(ib_e, "IXHD")
    ihd = bytearray(_read(stream, ihd_e))
    struct.pack_into("<I", ihd, 8, len(ib_data) // 2)
    ihd_e.payload = bytes(ihd)
    child(ib_e, "IXDT").payload = bytes(ib_data)
    # SBMCs, buffer dependency lists, MDID, MODL (chassis_variants.fill_entry's way)
    fresh_uids = [child(e, "SBBH").payload[:8] for e in new_sbmc]
    last = max(i for i, e in enumerate(drsp.children) if e.tag == "SBMC")
    drsp.children = drsp.children[: last + 1] + new_sbmc + drsp.children[last + 1 :]
    dp = child(t_e, "VXDP")
    dd = _read(stream, dp)
    n = len(dd) // 9
    users = [dd[i * 8 : i * 8 + 8] for i in range(n)] + fresh_uids
    dp.payload = b"".join(users) + bytes(len(users))
    idp = child(ib_e, "IXDP")
    idp.payload = _read(stream, idp) + b"".join(fresh_uids)
    mdid = next(e for e in drsp.children if e.tag == "MDID")
    old = _read(stream, mdid)
    ids = [old[i : i + 8] for i in range(0, len(old), 8)]
    at = max(i for i, u in enumerate(ids) if u in sbmc) + 1
    ids = ids[:at] + fresh_uids + ids[at:]
    if maco is not None:
        materials = [e for e in drsp.children if e.tag == "MACO"]
        last = ids.index(_read(stream, child(materials[-1], "MAHE"))[:8])
        ids.insert(last + 1, accent_uid)
        drsp.children.insert(drsp.children.index(materials[-1]) + 1, maco)
    mdid.payload = b"".join(ids)
    for (pi, li), subs in new_lods.items():
        mask, uids, extras = parts[pi][li]
        parts[pi][li] = (mask, list(uids) + [u for u, _ in subs], list(extras) + [x for _, x in subs])
    modl_entry.payload = cv._write_modl(modl, parts)
    return added_tris
