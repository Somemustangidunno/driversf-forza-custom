"""The dents of a crushed car, taken from the game's own car that is nearest to it (the SFPD fork).

A vanilla car's crushed shape (semantic 12) is modelled by hand: the noses fold back alike, but the dents of wings, doors and quarters go another
way on every car, so the per-role mean `mesh_fields.synthesize_crush` was fitted to has next to none there, and a one-piece Forza body stayed
whole between its crushed bumpers (the user, 2026-12-28). Until the host-free builds each car had the dents of its host. So it has again: the
host `handling_dsf.ranked_hosts` puts first (781 of the 857 cars of the last hosted build had the same one), read from the player's archive.

The dents are read off the host's skin: the nearest points of its triangles, in coordinates normalised by both cars' boxes, with the crush its
corners have there. Its exterior entry is used, which has no inner parts: skin and structure of the Forza car then move together.

The chassis panel is dented by a hit from behind only, so the body ahead of the front doors goes on the front structure (`DamagePlan._nose_structure`),
as the wings and the frame of the game's cars do; on the chassis it never dented in a frontal crash (seen in the game, 2026-12-28)."""

from __future__ import annotations

from collections import OrderedDict
from dataclasses import dataclass

import numpy as np

from dsfforza.formats import vehicle_mesh as vm
from dsfforza.formats.vehicle_mesh import child, payload

# The panels that take each other's dents: those the game crushes together (Driver.exe 0x8806D0: every panel below the front structure has the
# car's front damage, the chassis and what is left the rear's; the doors are worked out from their neighbours).
GROUP = {
    38: "chassis",
    **dict.fromkeys((37, 33, 34), "nose"),
    **{r: f"door {r}" for r in (31, 32, 52, 53, 54, 55)},
    **dict.fromkeys((35, 50, 51), "front"),
    36: "rear",
    4: "bonnet",
    **dict.fromkeys((5, 124), "boot"),
}
FRONT_DOORS = (31, 32)
FITTED = (
    *FRONT_DOORS,
    52,
    53,
    54,
    55,
    4,
    5,
)  # panels with shut lines all around: their box on the host's, so that edges stay edges
NEAR = 24  # triangles looked at, by their middles
BLEND = 4  # of them, the nearest that are blended
SOFT = 0.004  # normalised: the blend's width where triangles are equally near
CHUNK = 256
TURNED = 0.15  # normalised: how much farther a triangle at a right angle counts
LEAST_BODY = 0.01  # m: the mean body crush of a host worth taking (the trailers have none)
_CACHE: OrderedDict[tuple, HostDents | None] = OrderedDict()
_CACHE_MAX = 8


@dataclass
class HostDents:
    lo: np.ndarray
    hi: np.ndarray
    groups: dict[
        str, tuple[np.ndarray, np.ndarray]
    ]  # group -> (triangles (n, 3, 3) normalised, their corners' crush (n, 3, 3) in m)
    boxes: dict[str, tuple[np.ndarray, np.ndarray]]  # group -> (lo, hi) in m
    skin: tuple[np.ndarray, np.ndarray] | None = None  # (triangles normalised, the role of each)

    def roles_at(self, tris: np.ndarray, lo, hi) -> np.ndarray:
        """The role of the host's skin nearest to each of a car's triangles (n, 3, 3), the car's box lo, hi laid on the host's; a skin that
        faces another way counts as farther."""
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        q = (tris - (lo + hi) / 2) / np.maximum((hi - lo) / 2, 1e-3)
        mine, (skin, roles) = _facing(q), self.skin
        theirs, middles, at = _facing(skin), skin.mean(1), q.mean(1)
        near = min(NEAR, len(skin))
        out = np.empty(len(q), int)
        for s in range(0, len(q), CHUNK):
            p = at[s : s + CHUNK]
            d2 = (p**2).sum(1)[:, None] + (middles**2).sum(1)[None] - 2 * p @ middles.T
            pick = np.argpartition(d2, near - 1, axis=1)[:, :near]
            dist, _ = _closest(p[:, None], skin[pick])
            dist += TURNED * (1 - np.abs((mine[s : s + CHUNK, None] * theirs[pick]).sum(-1)))
            out[s : s + CHUNK] = roles[pick[np.arange(len(p)), dist.argmin(1)]]
        return out

    def door_line(self) -> tuple[float, float] | None:
        """(rear, front) z of the host's front doors."""
        found = [self.boxes[g] for r in FRONT_DOORS if (g := GROUP[r]) in self.boxes]
        return (min(b[0][2] for b in found), max(b[1][2] for b in found)) if found else None

    def nose_line(self, lo, hi, doors: tuple[float, float] | None) -> float | None:
        """The z ahead of which the body of a car with the box lo, hi is its nose: the front edge of its front doors, or where the host's is."""
        if doors is not None:
            return doors[1]
        line = self.door_line()
        return (
            None
            if line is None
            else float(lo[2] + (line[1] - self.lo[2]) / (self.hi[2] - self.lo[2]) * (hi[2] - lo[2]))
        )

    def crush(self, role: int, points: np.ndarray, lo, hi, doors=None, box=None) -> np.ndarray | None:
        """The crush (n, 3) of points of a panel of this role on a car with the box lo, hi; None for a role without dents of the host's.
        `doors`: (rear, front) z of the car's front doors, laid on the host's. `box`: the panel's own (lo, hi), used for FITTED roles."""
        group = GROUP.get(int(role))
        if group is None:
            return None
        if group not in self.groups:
            group, box = "body", None
        if group not in self.groups:
            return None
        lo, hi = np.asarray(lo, float), np.asarray(hi, float)
        at = np.array(points, float)
        if box is not None and role in FITTED:
            (a, b), (c, d) = (np.asarray(e, float) for e in box), self.boxes[group]
            at = c + np.clip((at - a) / np.maximum(b - a, 1e-3), 0, 1) * (d - c)
        else:
            share = (at - lo) / np.maximum(hi - lo, 1e-3)
            line = self.door_line()
            if (
                doors is not None
                and line is not None
                and lo[2] < doors[0] < doors[1] < hi[2]
                and self.lo[2] < line[0] < line[1] < self.hi[2]
            ):
                at[:, 2] = np.interp(at[:, 2], (lo[2], *doors, hi[2]), (self.lo[2], *line, self.hi[2]))
                at[:, :2] = (self.lo + share * (self.hi - self.lo))[:, :2]
            else:
                at = self.lo + share * (self.hi - self.lo)
        tris, moved = self.groups[group]
        q = (at - (self.lo + self.hi) / 2) / np.maximum((self.hi - self.lo) / 2, 1e-3)
        return _off_skin(q, tris, moved) * ((hi - lo) / np.maximum(self.hi - self.lo, 1e-3))


def _facing(tris: np.ndarray) -> np.ndarray:
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    return n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)


def _off_skin(q: np.ndarray, tris: np.ndarray, moved: np.ndarray) -> np.ndarray:
    middles = tris.mean(1)
    near, blend = min(NEAR, len(tris)), min(BLEND, len(tris))
    out = np.empty_like(q)
    m2 = (middles**2).sum(1)
    for s in range(0, len(q), CHUNK):
        p = q[s : s + CHUNK]
        d2 = (p**2).sum(1)[:, None] + m2[None] - 2 * p @ middles.T
        pick = np.argpartition(d2, near - 1, axis=1)[:, :near]
        dist, share = _closest(p[:, None], tris[pick])
        best = np.argpartition(dist, blend - 1, axis=1)[:, :blend]
        w = 1 / (np.take_along_axis(dist, best, 1) + SOFT) ** 2
        w /= w.sum(1, keepdims=True)
        at = np.einsum(
            "nkc,nkca->nka", np.take_along_axis(share, best[..., None], 1), moved[np.take_along_axis(pick, best, 1)]
        )
        out[s : s + CHUNK] = (w[..., None] * at).sum(1)
    return out


def _closest(p: np.ndarray, tri: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """(distance (n, k), corner shares (n, k, 3)) of the points of triangles (n, k, 3, 3) nearest to p (n, 1, 3): the foot of the
    perpendicular when it is inside, else the nearest point of the three sides."""
    a, b, c = tri[..., 0, :], tri[..., 1, :], tri[..., 2, :]
    e0, e1, v = b - a, c - a, p - a
    d00, d01, d11 = (e0 * e0).sum(-1), (e0 * e1).sum(-1), (e1 * e1).sum(-1)
    d20, d21 = (v * e0).sum(-1), (v * e1).sum(-1)
    den = np.maximum(d00 * d11 - d01 * d01, 1e-18)
    s, t = (d11 * d20 - d01 * d21) / den, (d00 * d21 - d01 * d20) / den
    share = np.stack([1 - s - t, s, t], -1)
    dist = np.where((share >= 0).all(-1), np.linalg.norm(np.einsum("nkc,nkca->nka", share, tri) - p, axis=-1), np.inf)
    for i, j in ((0, 1), (1, 2), (2, 0)):
        u, side = tri[..., i, :], tri[..., j, :] - tri[..., i, :]
        f = np.clip(((p - u) * side).sum(-1) / np.maximum((side * side).sum(-1), 1e-18), 0, 1)
        d = np.linalg.norm(u + f[..., None] * side - p, axis=-1)
        less = d < dist
        dist = np.where(less, d, dist)
        edge = np.zeros_like(share)
        edge[..., i], edge[..., j] = 1 - f, f
        share = np.where(less[..., None], edge, share)
    return dist, share


def of_car(media: str, stream) -> tuple[HostDents, dict] | None:
    """(the dents of the game's car nearest to this one, what the report says of it), read from the vanilla archive `stream` is; None when it
    is no whole archive or no host is found (the plan then has the synthesized crush)."""
    from dsfforza.build import handling_dsf, host_select
    from dsfforza.formats import chnk

    entries = chnk.read_chunk(stream, 0).entries
    hosts = {h["id"]: h for h in host_select.survey()}
    try:
        order, _ = handling_dsf.ranked_hosts(media)
    except (SystemExit, KeyError, ValueError):
        order = []
    for host_id in [
        *order[:5],
        266,
    ]:  # (the Desanne, the template of every host-free car, when nothing is known of this one)
        at = hosts[host_id]["vehc"]
        if len(at) < 3 or at[-1] >= len(entries) or entries[at[0]].tag != "VEHC" or entries[at[-1]].tag != "VEHC":
            continue
        key = (getattr(stream, "name", id(stream)), host_id)
        if key not in _CACHE:
            _CACHE[key] = read(stream, entries[at[0]], entries[at[-1]])
            if len(_CACHE) > _CACHE_MAX:
                _CACHE.popitem(last=False)
        if (dents := _CACHE[key]) is not None:
            return dents, {"host": host_id, "model": hosts[host_id]["model"]}
    return None


def read(stream, full, exterior) -> HostDents | None:
    """The dents of a car of the archive (its full and exterior entries); None for one that hardly crushes."""
    from dsfforza.convert.damage.core import load_mesh
    from dsfforza.convert.damage.host import _vb_decoded, host_panels

    nonr = child(full, "NONR")
    panels = host_panels(payload(stream, child(nonr, "UPVH")), payload(stream, child(nonr, "MODL")))
    roles = {pair[1]: panel.role for pair, panel in panels.items()}
    mesh, decoded = load_mesh(stream, exterior), {}
    found: dict[str, list] = {}
    skin, skin_roles = [], []
    lows, highs = [], []
    for n in mesh.parts[0].lods[0].submodels:
        sub = mesh.submodels[n]
        at, crushed, panel = _vb_decoded(mesh.vertex_buffers[sub.vertex_buffer], decoded)
        tris = np.asarray(vm.submodel_tris(mesh, sub))
        if crushed is None or panel is None or not len(tris):
            continue
        lows.append(at[tris].min((0, 1)))
        highs.append(at[tris].max((0, 1)))
        own_panel = panel[tris[:, 0], 1]
        for b1 in np.unique(own_panel):
            if group := GROUP.get(roles.get(int(b1), -1)):
                own = tris[own_panel == b1]
                found.setdefault(group, []).append((at[own], (crushed - at)[own]))
                skin.append(at[own])
                skin_roles.append(np.full(len(own), roles[int(b1)]))
    if "chassis" not in found:
        return None
    lo, hi = np.min(lows, 0), np.max(highs, 0)
    found["body"] = [
        part for g, parts in found.items() if g in ("chassis", "nose") or g.startswith("door") for part in parts
    ]
    groups = {g: (np.concatenate([a for a, _ in v]), np.concatenate([m for _, m in v])) for g, v in found.items()}
    if np.linalg.norm(groups["body"][1], axis=-1).mean() < LEAST_BODY:
        return None
    boxes = {g: (a.min((0, 1)), a.max((0, 1))) for g, (a, _) in groups.items()}

    def normalised(a: np.ndarray) -> np.ndarray:
        return (a - (lo + hi) / 2) / np.maximum((hi - lo) / 2, 1e-3)

    return HostDents(
        lo,
        hi,
        {g: (normalised(a), m) for g, (a, m) in groups.items()},
        boxes,
        (normalised(np.concatenate(skin)), np.concatenate(skin_roles)),
    )
