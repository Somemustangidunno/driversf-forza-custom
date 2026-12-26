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
from dsfforza.formats import vehicle_mesh as vm
from dsfforza.formats.chnk import child

# (paint, the trim drawn instead) per entry: the full entry's shared materials, the exterior entry's own pair (same atlas, 00122b73)
PAIRS = {dc.PAINT: dc.TRIM, bytes.fromhex("10122b9653b14e2a"): bytes.fromhex("10122b9753b14e2a")}
GLASS = {dc.GLASS, bytes.fromhex("10122b9953b14e2a")}  # the full entry's shared glass, the exterior's own
WHITE_UV = (0.030, 0.045)  # the white block at the shared atlas's top left (u 0.004..0.057, v 0.008..0.086)
HALF_WIDTH = 0.11  # m: a 22 cm stripe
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


def _read(stream, e):
    return clone_vehicle.read_leaf(stream, e)


def _clip(poly, sign: float, limit: float):
    """Sutherland-Hodgman against sign * x <= limit; poly: list of (pos float[3], source vertex index)."""
    out = []
    n = len(poly)
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        ina, inb = sign * a[0][0] <= limit, sign * b[0][0] <= limit
        if ina:
            out.append(a)
        if ina != inb:
            t = (limit - sign * a[0][0]) / (sign * (b[0][0] - a[0][0]))
            pos = a[0] + t * (b[0] - a[0])
            out.append((pos, a[1] if t < 0.5 else b[1]))  # attributes from the nearer corner
    return out


def add_stripe(stream, vehc, new_uid, half_width: float = HALF_WIDTH, skip_z=()) -> int:
    """Adds the stripe to one entry; returns the stripe triangles added."""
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
    for d in sbbh.values():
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
        for t in tri:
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
    added_tris = 0
    new_sbmc, new_lods = [], {}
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
                verts, tris = [], []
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
                    if any(lo <= cen[2] <= hi for lo, hi in skip_z):
                        continue  # a span set by hand (the engine cover's vent)
                    cell = (int(np.floor(cen[0] / CELL)), int(np.floor(cen[2] / CELL)))
                    if cell not in clear or cen[1] < top[cell][0] - OUTER:
                        continue  # under another surface, or not the car's colour there
                    if n[1] < 0:
                        n = -n  # winding either way: the lift goes up
                    poly = [(pos[k], int(tri[k])) for k in range(3)]
                    if all(abs(p[0][0]) > half_width for p in poly) and (
                        all(p[0][0] > 0 for p in poly) or all(p[0][0] < 0 for p in poly)
                    ):
                        continue
                    poly = _clip(_clip(poly, 1.0, half_width), -1.0, half_width)
                    if len(poly) < 3:
                        continue
                    start = len(verts)
                    for p, src in poly:
                        q = np.round((p + n * LIFT) * UNIT).astype(int)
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
    mdid.payload = b"".join(ids[:at] + fresh_uids + ids[at:])
    for (pi, li), subs in new_lods.items():
        mask, uids, extras = parts[pi][li]
        parts[pi][li] = (mask, list(uids) + [u for u, _ in subs], list(extras) + [x for _, x in subs])
    modl_entry.payload = cv._write_modl(modl, parts)
    return added_tris
