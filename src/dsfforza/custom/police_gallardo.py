"""The two custom Gallardos as SFPD cars: DSF's own LP 560-4 in black, its doors white, the badge on them and the vanilla cop's lightbar on
the roof with its siren lamps lit.

The doors are the car's own panels (every vertex carries its panel's number), so the white is the door to its shut line, with the lines and
the handle the paint's mask draws (the shared atlas's blue channel) kept. White, badge and bar are drawn by copies of the car's own Chassis and
Lights materials with a texture of their own: the shared atlas at the doors' UVs in white, and a row of flat colours under it.
"""

from __future__ import annotations

import copy
import struct

import numpy as np

from dsfforza.build import clone_vehicle
from dsfforza.convert import chassis_variants as cv
from dsfforza.convert import dsf_materials as dm
from dsfforza.convert import lights, police
from dsfforza.convert.forza2dsf.vertices import spherical
from dsfforza.custom import stripe
from dsfforza.formats import carbin, dds
from dsfforza.formats import vehicle_mesh as vm
from dsfforza.formats.chnk import child

SIZE = 512  # texels: the doors' lines are 2 to 3 of the shared atlas's 1024
CELL = 16  # texels of a flat colour's cell, in the rows above ART
ART = 64  # texels: the first row of the doors' part of the texture
OPAQUE, GLOW = 60, 255  # alpha: the Chassis material's specular mask, the Lights material's glow mask
WHITE = (
    206,
    206,
    210,
)  # the doors: police.WHITE as the paint shader shows it on the other police cars; the Chassis material draws it lighter
DOOR = ((-0.45, 0.88), (-0.15, 0.58))  # m (z, y): the box a door panel lies in, on the LP 560-4
FRAME = {  # the car's measurements as police.car_frame gives them (Forza space: front at -z), read off the LP 560-4
    "z_ws": -0.50,
    "z_rg": 0.42,
    "roof_y": 0.84,
    "half": 0.58,
    "door": (-0.86, 0.42, -0.11, 0.46),
    "door_seeds": [-0.27],
    "door_spans": [(-0.75, 0.25)],
    "door_centre": (-0.27, 0.19, 1.05, 0.56),
}
BAR_FORWARD = 0.45  # share of the way from the windscreen to the rear window
# The light entries that become the bar's sirens (its table's order; police.SIREN_ORDER's modules) and the lamp their lens lights with now: the two daytime strips go
# with the headlights beside them, the side repeaters with the front indicators, the rear fog and the reverse lamp stay dark.
GIVEN = {12: 14, 9: 11, 8: 13, 7: 10, 3: None, 2: None}


class Entry:
    """A VEHC entry's draw data, to read triangles from and to add submodels to."""

    def __init__(self, stream, vehc):
        self.stream = stream
        self.drsp = child(child(vehc, "MDXN"), "DRSP")
        self.modl_entry = child(child(vehc, "NONR"), "MODL")
        self.modl = self.read(self.modl_entry)
        self.parts = cv._parts_lods(self.modl)
        self.vbs, self.ibs, self.sbmc = {}, {}, {}
        for e in self.drsp.children:
            if e.tag == "VXCK":
                hd = self.read(child(e, "VXHD"))
                count, stride = struct.unpack_from("<II", hd, 8)
                offs, at = {}, 0
                for x in vm.parse_vdcl(self.read(child(e, "VDCL"))):
                    offs[x.semantic] = at
                    at += x.components * vm.COMPONENT_TYPES[x.type][1]
                rows = np.frombuffer(self.read(child(e, "VXDT")), np.uint8).reshape(count, stride).copy()
                self.vbs[hd[:8]] = {"entry": e, "rows": rows, "offs": offs, "new": []}
            elif e.tag == "IXCK":
                data = np.frombuffer(self.read(child(e, "IXDT")), "<u2").copy()
                self.ibs[self.read(child(e, "IXHD"))[:8]] = {"entry": e, "data": data, "new": []}
            elif e.tag == "SBMC":
                self.sbmc[self.read(child(e, "SBBH"))[:8]] = e
        self.sbbh = {u: self.read(child(e, "SBBH")) for u, e in self.sbmc.items()}
        self.added: list = []  # (part, lod, sub UID, MODL flag, SBMC entry)

    def read(self, e) -> bytes:
        return clone_vehicle.read_leaf(self.stream, e)

    def triangles(self, uid) -> tuple[dict, np.ndarray, np.ndarray]:
        """(vertex buffer, vertex numbers (n, 3), their places in the index buffer) of a submodel."""
        d = self.sbbh[uid]
        first, count = struct.unpack_from("<II", d, 0x38)
        at = np.arange(first, first + count).reshape(-1, 3)
        base = struct.unpack_from("<I", d, 0x20)[0]
        return self.vbs[d[16:24]], self.ibs[d[0x30:0x38]]["data"][at].astype(np.int64) + base, at

    def add(self, place, template: bytes, material: bytes, rows: np.ndarray, new_uid) -> None:
        """A submodel of `rows` (three vertices a triangle) at MODL place (part, lod), beside `template`'s, drawn with `material`."""
        d = bytearray(self.sbbh[template])
        vb, ib = self.vbs[bytes(d[16:24])], self.ibs[bytes(d[0x30:0x38])]
        unique, index = np.unique(rows, axis=0, return_inverse=True)
        d[0:8] = new_uid()
        d[8:16] = material
        struct.pack_into("<I", d, 0x20, len(vb["rows"]) + sum(len(r) for r in vb["new"]))
        struct.pack_into("<II", d, 0x38, len(ib["data"]) + sum(len(r) for r in ib["new"]), len(rows))
        vb["new"].append(unique)
        ib["new"].append(index.reshape(-1).astype("<u2"))
        e = copy.deepcopy(self.sbmc[template])
        child(e, "SBBH").payload = bytes(d)
        vb.setdefault("users", []).append(bytes(d[:8]))
        ib.setdefault("users", []).append(bytes(d[:8]))
        self.added.append((*place, bytes(d[:8]), 5, e))

    def write(self, macos, textures=()) -> None:
        """The buffers, dependency lists, materials and MODL written back (as custom/stripe.py does)."""
        for vb in self.vbs.values():
            rows = np.concatenate([vb["rows"], *vb["new"]])
            hd = bytearray(self.read(child(vb["entry"], "VXHD")))
            struct.pack_into("<I", hd, 8, len(rows))
            child(vb["entry"], "VXHD").payload = bytes(hd)
            child(vb["entry"], "VXDT").payload = rows.tobytes()
            if users := vb.get("users"):
                dp = child(vb["entry"], "VXDP")
                old = self.read(dp)
                n = len(old) // 9
                dp.payload = old[: n * 8] + b"".join(users) + bytes(n + len(users))
        for ib in self.ibs.values():
            data = np.concatenate([ib["data"], *ib["new"]])
            hd = bytearray(self.read(child(ib["entry"], "IXHD")))
            struct.pack_into("<I", hd, 8, len(data))
            child(ib["entry"], "IXHD").payload = bytes(hd)
            child(ib["entry"], "IXDT").payload = data.astype("<u2").tobytes()
            if users := ib.get("users"):
                dp = child(ib["entry"], "IXDP")
                dp.payload = self.read(dp) + b"".join(users)
        kids = list(self.drsp.children)
        last = max(i for i, e in enumerate(kids) if e.tag == "SBMC")
        kids[last + 1 : last + 1] = [e for *_, e in self.added]
        mdid = next(e for e in kids if e.tag == "MDID")
        raw = self.read(mdid)
        ids = [raw[i : i + 8] for i in range(0, len(raw), 8)]
        at = max(i for i, u in enumerate(ids) if u in self.sbmc) + 1
        ids[at:at] = [u for _, _, u, _, _ in self.added]
        own = [e for e in kids if e.tag == "MACO"]
        at = ids.index(self.read(child(own[-1], "MAHE"))[:8]) + 1
        ids[at:at] = [m.uid for m in macos]
        kids[kids.index(own[-1]) + 1 : kids.index(own[-1]) + 1] = [m.entry for m in macos]
        for uid, entry in textures:
            tex = [e for e in kids if e.tag == "TEXC"]
            at = ids.index(self.read(child(tex[-1], "UIDC"))[:8]) + 1
            ids.insert(at, uid)
            kids.insert(kids.index(tex[-1]) + 1, entry)
        mdid.payload = b"".join(ids)
        self.drsp.children = kids
        for part, lod, uid, flag, _ in self.added:
            mask, uids, extras = self.parts[part][lod]
            self.parts[part][lod] = (mask, [*uids, uid], [*extras, flag])
        self.modl_entry.payload = cv._write_modl(self.modl, self.parts)


class Material:
    def __init__(self, stream, template, uid: bytes, texture: bytes):
        self.uid = uid
        old = dm.material_info(stream, template)["textures"]
        self.entry = dm.retarget_material(stream, template, dict.fromkeys(old, texture), uid)


class Palette:
    """The texture: flat colours in cells at its top, the doors in white with their dark lines below."""

    def __init__(self, atlas):
        w, h, rgba = atlas
        mask = np.frombuffer(rgba, np.uint8).reshape(h, w, 4)[..., 2].astype(float) / 255
        rows = ((np.arange(SIZE - ART) + 0.5) / (SIZE - ART) * h).astype(int)
        cols = ((np.arange(SIZE) + 0.5) / SIZE * w).astype(int)
        art = np.minimum(
            np.minimum(mask[rows][:, cols], mask[rows][:, np.minimum(cols + 1, w - 1)]),
            mask[np.minimum(rows + 1, h - 1)][:, cols],
        )
        self.image = np.zeros((SIZE, SIZE, 4), np.uint8)
        self.image[ART:, :, :3] = (np.array(police.BLACK) + (np.array(WHITE) - police.BLACK) * art[..., None]).round()
        self.image[..., 3] = OPAQUE
        self.cells: dict = {}

    def door(self, uv: np.ndarray) -> np.ndarray:
        return np.column_stack([uv[:, 0], (ART + np.clip(uv[:, 1], 0, 1) * (SIZE - ART)) / SIZE])

    def flat(self, rgb, *, glow: bool = False) -> tuple[float, float]:
        key = (tuple(rgb), glow)
        if key not in self.cells:
            k = len(self.cells)
            y, x = divmod(k, SIZE // CELL)
            if (y + 1) * CELL > ART:
                raise ValueError("more flat colours than the texture has cells")
            self.image[y * CELL : (y + 1) * CELL, x * CELL : (x + 1) * CELL] = (*rgb, GLOW if glow else OPAQUE)
            self.cells[key] = ((x + 0.5) * CELL / SIZE, (y + 0.5) * CELL / SIZE)
        return self.cells[key]

    def dds(self) -> bytes:
        return dds.dds_file(self.image.tobytes(), SIZE, SIZE, mips=4)


def _positions(rows: np.ndarray) -> np.ndarray:
    return rows[:, :6].copy().view("<i2").reshape(-1, 3) / stripe.UNIT


def _half(rows: np.ndarray, at: int, n: int) -> np.ndarray:
    return rows[:, at : at + 2 * n].copy().view("<f2").reshape(-1, n)


def _section(tris_by_lod: dict) -> carbin.Section:
    """Paint triangles {lod: (n, 3, 3) in DSF space} as a Forza body section (turned half round about y), for police.py's badge and bar."""
    verts, subs = [], []
    for lod, tris in sorted(tris_by_lod.items()):
        turned = tris * (-1.0, 1.0, -1.0)
        normals = np.cross(turned[:, 1] - turned[:, 0], turned[:, 2] - turned[:, 0])
        normals /= np.maximum(np.linalg.norm(normals, axis=1, keepdims=True), 1e-12)
        out = np.sign(np.einsum("ij,ij->i", normals, turned.mean(1) - (0, 0.2, 0)))  # facing out, whatever the winding
        idx = []
        for tri, n, s in zip(turned, normals, out, strict=True):
            corners = tri if s >= 0 else tri[::-1]
            idx += range(len(verts), len(verts) + 3)
            verts += [
                carbin.Vertex(tuple(map(float, p)), (0.5, 0.5), (0.5, 0.5), tuple(map(float, n * (s or 1))))
                for p in corners
            ]
        subs.append(carbin.SubSection("body", lod, 4, (0.0, 1.0, 0.0, 1.0, 0.0, 1.0, 0.0, 1.0), idx))
    pts = np.array([v.position for v in verts])
    return carbin.Section("body", (0.0, 0.0, 0.0), tuple(pts.min(0)), tuple(pts.max(0)), verts, verts, subs, 0)


def _colour(name: str) -> tuple[int, int, int]:
    code = name.split("~", 1)[1]
    return int(code[:2], 16), int(code[2:4], 16), int(code[4:6], 16)


def _doors(entry: Entry, paint: bytes) -> dict[int, set]:
    """{part: the panel numbers of the doors}: the paint's panels that lie whole in the door box, on one side, and are a door's size."""
    boxes: dict = {}
    for part, lods in enumerate(entry.parts):
        for _, uids, _ in lods[:1]:
            for uid in uids:
                if uid in entry.sbbh and entry.sbbh[uid][8:16] == paint:
                    vb, tris, _ = entry.triangles(uid)
                    rows = vb["rows"][np.unique(tris)]
                    for panel in np.unique(rows[:, vb["offs"][9]]):
                        at = _positions(rows[rows[:, vb["offs"][9]] == panel])
                        boxes.setdefault((part, int(panel)), []).append(at)
    found: dict[int, set] = {}
    (z0, z1), (y0, y1) = DOOR
    for (part, panel), pts in boxes.items():
        p = np.concatenate(pts)
        lo, hi = p.min(0), p.max(0)
        side = lo[0] > 0.4 or hi[0] < -0.4
        if (
            side
            and lo[2] > z0 - 0.05
            and hi[2] < z1 + 0.05
            and lo[1] > y0 - 0.05
            and hi[1] < y1 + 0.05
            and hi[2] - lo[2] > 1.0
        ):
            found.setdefault(part, set()).add(panel)
    return found


def _spread(
    entry: Entry, near: np.ndarray, points: np.ndarray, normals: np.ndarray, uv, offs: dict, lamp: int = 0
) -> np.ndarray:
    """Vertices at `points` for a flat piece that rides on the paint vertices `near` (rows of the paint's buffer): panel, crush and all else as
    the nearest of them, moved along with it."""
    paint = entry.paint_vb
    at = _positions(near)
    nearest = np.concatenate(
        [
            ((p[:, None] - at) ** 2).sum(2).argmin(1)
            for p in np.array_split(points, max(1, len(points) // 256 + 1))
            if len(p)
        ]
    )
    src = near[nearest]
    stride = max(offs.values()) + 8
    out = np.zeros((len(points), stride), np.uint8)
    out[:, :8] = src[:, :8]
    out[:, :6] = np.round(points * stripe.UNIT).astype("<i2").view(np.uint8).reshape(-1, 6)
    uvs = np.broadcast_to(np.asarray(uv, "<f2"), (len(points), 2)).copy()
    out[:, offs[8] : offs[8] + 4] = uvs.view(np.uint8).reshape(-1, 4)
    out[:, offs[9] : offs[9] + 4] = src[:, paint["offs"][9] : paint["offs"][9] + 4]
    out[:, offs[9] + 2] = lamp
    out[:, offs[5] : offs[5] + 4] = src[:, paint["offs"][5] : paint["offs"][5] + 4]
    out[:, offs[5] : offs[5] + 2] = np.array([spherical(tuple(n)) for n in normals], np.uint8)[:, :2]
    crushed = _half(src, paint["offs"][12], 4).astype(float)
    crushed[:, :3] += points - at[nearest]
    out[:, offs[12] : offs[12] + 8] = crushed.astype("<f2").view(np.uint8).reshape(-1, 8)
    return out


def _white_doors(
    entry: Entry, paint: bytes, doors: dict, chassis: bytes, material: bytes, palette: Palette, new_uid
) -> dict:
    """The doors' paint triangles taken out of the paint and drawn in white; {(part, lod): their rows of the paint's buffer}."""
    offs = entry.vbs[entry.sbbh[chassis][16:24]]["offs"]
    taken = {}
    for part, panels in doors.items():
        for lod, (_, uids, _) in enumerate(entry.parts[part]):
            for uid in uids:
                if uid not in entry.sbbh or entry.sbbh[uid][8:16] != paint:
                    continue
                vb, tris, places = entry.triangles(uid)
                own = np.isin(vb["rows"][tris[:, 0], vb["offs"][9]], list(panels))
                if not own.any():
                    continue
                rows = vb["rows"][tris[own].reshape(-1)]
                ib = entry.ibs[entry.sbbh[uid][0x30:0x38]]["data"]
                ib[places[own]] = ib[places[own][:, :1]]  # no area: the paint draws nothing there
                white = np.zeros((len(rows), max(offs.values()) + 8), np.uint8)
                white[:, :8] = rows[:, :8]
                uv = palette.door(_half(rows, vb["offs"][8], 2).astype(float))
                white[:, offs[8] : offs[8] + 4] = uv.astype("<f2").view(np.uint8).reshape(-1, 4)
                for sem, n in ((9, 4), (5, 4), (12, 8)):
                    white[:, offs[sem] : offs[sem] + n] = rows[:, vb["offs"][sem] : vb["offs"][sem] + n]
                entry.add((part, lod), chassis, material, white, new_uid)
                taken.setdefault((part, lod), []).append(rows)
    return {k: np.concatenate(v) for k, v in taken.items()}


def paint(
    stream, vehc, chassis_template, lights_template, texture: bytes, palette: Palette, lamps: dict, new_uid
) -> tuple:
    """One entry (full or exterior) made a police car's; (the Entry, its new materials, what was done). `lamps`: {bar module: light id}."""
    entry = Entry(stream, vehc)
    base = next(p for p in stripe.PAIRS if any(d[8:16] == p for d in entry.sbbh.values()))
    entry.paint_vb = next(entry.vbs[d[16:24]] for d in entry.sbbh.values() if d[8:16] == base)
    chassis = next(u for u, d in entry.sbbh.items() if d[8:16] == stripe.PAIRS[base])
    lens = next(u for u, d in entry.sbbh.items() if d[8:16] == base)  # the paint's buffer has the lens layout
    solid = Material(stream, chassis_template, new_uid(), texture)
    glow = Material(stream, lights_template, new_uid(), texture)
    # everything outside, per level, for the bar's feet and the badge's surface
    levels: dict = {}
    roof = []
    for part, lods in enumerate(entry.parts):
        for lod, (_, uids, _) in enumerate(lods):
            for uid in uids:
                if uid in entry.sbbh and entry.sbbh[uid][8:16] == base:
                    vb, tris, _ = entry.triangles(uid)
                    if len(tris):
                        levels.setdefault(lod + 1, []).append(
                            _positions(vb["rows"][tris.reshape(-1)]).reshape(-1, 3, 3)
                        )
                        roof.append((part, lod, vb["rows"][np.unique(tris)]))
    body = _section({lod: np.concatenate(t) for lod, t in levels.items()})
    doors = _doors(entry, base)
    taken = _white_doors(entry, base, doors, chassis, solid.uid, palette, new_uid)
    for vb in entry.vbs.values():
        moved = [(old, new) for old, new in lamps["moved"].items()]
        col = vb["rows"][:, vb["offs"][9] + 2]
        was = col.copy()
        for old, new in moved:
            col[was == old + 1] = 0 if new is None else new + 1
    solid_offs = entry.vbs[entry.sbbh[chassis][16:24]]["offs"]
    lens_offs = entry.vbs[entry.sbbh[lens][16:24]]["offs"]
    assets = police.vanilla_assets()
    frame = dict(FRAME)
    count = {"doors": sum(len(v) // 3 for v in taken.values()), "badge": 0, "bar": 0}
    star = police.star_decals([body], set(levels), frame, assets, police.door_surface_x([body], frame))
    for (part, lod), near in taken.items():
        side = np.sign(_positions(near)[:, 0].mean())
        sided = abs(_positions(near)[:, 0].mean()) > 0.4  # a door of its own part; else both doors are in this one
        for sub in star.subsections:
            if sub.lod != lod + 1:
                continue
            pool = star.vertices_for(sub)
            tris = [t for t in sub.triangles() if not sided or -pool[t[0]].position[0] * side > 0]
            if not tris:
                continue
            pts = np.array([[pool[i].position for i in t] for t in tris]).reshape(-1, 3) * (-1, 1, -1)
            nrm = np.array([[pool[i].normal for i in t] for t in tris]).reshape(-1, 3) * (-1, 1, -1)
            rows = _spread(entry, near, pts, nrm, palette.flat(_colour(sub.material)), solid_offs)
            entry.add((part, lod), chassis, solid.uid, rows, new_uid)
            count["badge"] += len(tris)
    bar, sirens = police.lightbar([body], set(levels), frame, assets, BAR_FORWARD)
    top = {}  # the body part the roof is of, on each level: where the bar hangs
    for part, lod, rows in roof:
        at = _positions(rows)
        on = (np.abs(at[:, 0]) < 0.5) & (np.abs(at[:, 2]) < 0.45) & (at[:, 1] > FRAME["roof_y"] - 0.1)
        if on.sum() > (0 if lod not in top else len(top[lod][1])):
            top[lod] = (part, rows[on])
    for section in bar:
        module = int(section.name[len("police_siren") :])
        for sub in section.subsections:
            if sub.lod - 1 not in top:
                continue
            part, near = top[sub.lod - 1]
            pool = section.vertices_for(sub)
            pts = np.array([[pool[i].position for i in t] for t in sub.triangles()]).reshape(-1, 3) * (-1, 1, -1)
            nrm = np.array([[pool[i].normal for i in t] for t in sub.triangles()]).reshape(-1, 3) * (-1, 1, -1)
            lit = sub.material.startswith(police.SIREN_TECHNIQUE)
            uv = palette.flat(_colour(sub.material), glow=lit)
            if lit:
                entry.add(
                    (part, sub.lod - 1),
                    lens,
                    glow.uid,
                    _spread(entry, near, pts, nrm, uv, lens_offs, lamps["light"][module] + 1),
                    new_uid,
                )
            else:
                entry.add(
                    (part, sub.lod - 1), chassis, solid.uid, _spread(entry, near, pts, nrm, uv, solid_offs), new_uid
                )
            count["bar"] += len(pts) // 3
    return entry, [solid, glow], count, sirens


def siren_lamps() -> dict:
    """{"light": {bar module: light id}, "moved": {given light id: the light its lens has now}}."""
    return {"light": dict(zip(police.SIREN_ORDER, GIVEN, strict=True)), "moved": dict(GIVEN)}


def light_sirens(upvh: bytes, sirens: list, lamps: dict) -> bytes:
    """The hierarchy with the given light entries as the bar's sirens, hung under the root (nothing that breaks off takes them along)."""
    from dsfforza.formats import upvh as uv

    h = uv.parse(upvh)
    data = bytearray(h.data)
    rows = {
        struct.unpack_from("<I", data, h.offsets["lights"] + i * 0x40 + 40)[0]: i for i in range(h.counts["lights"])
    }
    for spec in sirens:
        i = rows[lamps["light"][int(spec["section"][len("police_siren") :])]]
        o = h.offsets["lights"] + i * 0x40
        (x, y, z), (dx, dy, dz) = spec["position"], spec["direction"]
        struct.pack_into("<3f", data, o, -x, y, -z)
        struct.pack_into("<3f", data, o + 16, -dx, dy, -dz)
        struct.pack_into("<I", data, o + 44, spec["flags"])
    lights.rehome_lights(data, [rows[v] for v in lamps["light"].values()])
    return bytes(data)


def apply(stream, clones, atlas, prefix: bytes) -> dict:
    """The cloned LP 560-4 (full, interior, exterior entry) made a police car in place."""
    counter = [0]

    def new_uid() -> bytes:
        counter[0] += 1
        return clone_vehicle.vanilla_like_uid(prefix, counter[0])

    palette, lamps, texture = Palette(atlas), siren_lamps(), new_uid()
    drsps = [child(child(v, "MDXN"), "DRSP") for v in clones]
    full = dm.host_materials(stream, drsps[0])
    near = {**dm.host_materials(stream, drsps[1], lod1=True), **dm.host_materials(stream, drsps[2], lod1=True)}
    done, made, sirens = {}, [], []
    for name, k, found in (("full", 0, full), ("exterior", 2, near)):
        entry, materials, done[name], sirens = paint(
            stream, clones[k], found[dm.CHASSIS][0], found[dm.LIGHTS_MAT][0], texture, palette, lamps, new_uid
        )
        made.append((k, entry, materials))
    blob = palette.dds()
    for k, entry, materials in made:
        textures = [(texture, dm.texture_entry(child(drsps[0], "TEXC"), blob, texture))] if k == 0 else []
        entry.write(materials, textures)
    leaf = next(c for c in child(clones[0], "NONR").children if c.tag == "UPVH")
    leaf.payload = light_sirens(clone_vehicle.read_leaf(stream, leaf), sirens, lamps)
    return done
