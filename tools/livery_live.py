"""Live police livery editor: a page in the browser that redraws a car's white paint as you edit the shapes.

    uv run python tools/livery_live.py [--port 8765]      then open http://127.0.0.1:8765

Pick a police car (tools/batches/police.txt) and a LOD; the page shows the converter's own result (police.apply) from the driver's
side, front on the left. Draw, with a click for each point and Enter (or a double click) to close a shape:
  door   the door's outline (police-livery.json "door_poly": no door finder, the badge in its middle)
  add    white goes here ("fill")        remove   the white is cut out of here ("clear")
Ctrl+Z / Ctrl+Y undo and redo, the mouse wheel zooms, drag a point to move it, right-click a point to delete it. Every change converts the car again (a few seconds) and redraws it.
Save writes the car's entry in tools/batches/police-livery.json, which the next police build reads. The picture is a flat shaded view
of the mesh, not the game's lighting: the in-game look still needs an install.
"""

from __future__ import annotations

import argparse
import base64
import contextlib
import io
import json
import math
import re
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from dsfforza import REPO
from dsfforza.convert import forza_materials as fm
from dsfforza.convert import police
from dsfforza.convert.forza2dsf.car import load_car

PPM = round(
    1 / police.CELL
)  # picture pixels per metre: one per brush cell (police.CELL), so a brush cell is one picture pixel and follows every colour change
MARGIN = 20
CACHE_DIR = REPO / "out" / "cache"
CARS: dict = {}  # media -> (ForzaCar, extent)


def police_list() -> list[tuple[str, str]]:
    out = []
    for line in (REPO / "tools" / "batches" / "police.txt").read_text(encoding="utf-8").splitlines():
        parts = line.split("#")[0].split()
        if len(parts) >= 2:
            out.append((parts[0].partition("@")[0], parts[1]))
    return out


def find_folder(name: str) -> Path:
    for game in ("fm4", "fh1", "fh2"):
        for p in (CACHE_DIR / game).iterdir():
            if p.name.lower() == name.lower():
                return p
    raise FileNotFoundError(name)


def car_of(name: str):
    if name not in CARS:
        car = load_car(find_folder(name), name.lower())
        pts = []
        for s in car.body:
            for sub in s.subsections:
                if sub.lod == 1:
                    pts.append(police._positions(s, sub))
        p = np.concatenate([q for q in pts if len(q)])
        c = police.CELL  # the picture's edges on the cell grid, so its pixels are the cells
        CARS[name] = (
            car,
            (
                math.floor(p[:, 2].min() / c) * c,
                math.ceil(p[:, 2].max() / c) * c,
                math.floor(p[:, 1].min() / c) * c,
                math.ceil(p[:, 1].max() / c) * c,
            ),
        )
    return CARS[name]


def editable(tweaks: dict) -> dict:
    """The shapes of a tweaks dict as the page edits them: {"door": [[z, y]...] | None, "fill": [...], "clear": [...]}."""
    return {
        "door": tweaks.get("door_poly"),
        "fill": [
            b["poly"] for b in tweaks.get("fill", ()) if "poly" in b and not b.get("cell")
        ],  # (the brush's own triangles are not shapes)
        "clear": [b["poly"] for b in tweaks.get("clear", ()) if "poly" in b and not b.get("cell")],
        "runs": {
            k: list(tweaks.get("cells", {}).get(k, ())) for k in ("fill", "clear")
        },  # the brush's cells (police.cell_boxes)
    }


def _corners(poly) -> tuple:
    return tuple(sorted((round(z, 3), round(y, 3)) for z, y in poly))


def merged(name: str, shapes: dict) -> dict:
    """The car's tweaks with the page's shapes in place of its polygon ones (boxes in door fractions are kept)."""
    tw = json.loads(json.dumps(police.tweaks_for(name)))
    runs = shapes.get("runs") or {}
    for key in ("fill", "clear"):
        cells = police.cell_boxes(runs.get(key, ()))
        own = {
            _corners(b["poly"]) for b in cells
        }  # a shape that is one of the brush's triangles came from an earlier page that listed them as shapes
        tw[key] = (
            [b for b in tw.get(key, ()) if "poly" not in b and not b.get("cell")]
            + [{"poly": p} for p in shapes.get(key, ()) if len(p) >= 3 and _corners(p) not in own]
            + cells
        )
    tw["cells"] = {k: list(runs.get(k, ())) for k in ("fill", "clear")}
    if shapes.get("door") and len(shapes["door"]) >= 3:
        tw["door_poly"] = shapes["door"]
    else:
        tw.pop("door_poly", None)
    return tw


BACKGROUND = (150, 160, 170)
SHUT_LINE = (
    24,
    24,
    28,
)  # the door's shut line (and any seam of the car's plastic between its paint and white): drawn dark, not the mid grey of a pixel that half a thin triangle covers
WALL_NX = 0.7  # a paint triangle this edge-on to the side (|normal x|) is a wall: the gap round a door that is geometry in the car's own paint (the 2014 Stingray's)
# Cars whose door gap is a strip of their own paint (the rule below): it blackened pieces of other cars (the Gallardo's roof pillars), so it is
# opt-in per car
WALL_CARS = {"che_corvettestingray_14", "dod_vipersrt10_03"}
WALL_REACH = 0.02  # m: a wall within this far of the white is the door's shut line; the cars' other creases are not
SEAM_REACH = 4  # pixels: a seam has paint or white within this far on both sides


def _shut_lines(seam, kinds):
    """(H, W) of the colour picture: the pixels `seam` (where non-paint, non-glass triangles are drawn) that lie between paint or white on both
    sides, horizontally or vertically."""
    body = (kinds == CLASS_PAINT) | (kinds == CLASS_WHITE)
    thin = np.zeros(seam.shape, bool)
    for axis in (0, 1):
        before, after = np.zeros_like(body), np.zeros_like(body)
        for k in range(1, SEAM_REACH + 1):
            before |= np.roll(body, k, axis=axis)
            after |= np.roll(body, -k, axis=axis)
        thin |= before & after
    return seam & thin


COVER = 4  # the white's coverage is measured this many times finer than a cell
SUPERSAMPLE = 2  # the colour picture's drawing scale
MIRROR_REACH = np.array([0.06, 0.04, 0.06])  # m round the mirror (x, y, z) that its base reaches


def mirror_box(body):
    """(low, high) corners of the driver's side mirror with MIRROR_REACH all round, or None."""
    pts = [
        v.position
        for s in body
        if s.name.lower().startswith("mirror")
        for sub in s.subsections
        for v in s.vertices_for(sub)
        if v.position[0] < 0
    ]
    if not pts:
        return None
    pts = np.array(pts)
    return pts.min(0) - MIRROR_REACH, pts.max(0) + MIRROR_REACH


CLASS_PAINT, CLASS_WHITE, CLASS_STAR = (
    60,
    120,
    240,
)  # the class picture's grey: the car's own paint / the paint made white / the star (anything else is 0)


def _visible(tris, W: int, H: int, z0: float, y1: float):  # noqa: N803
    """Index of the nearest triangle on every pixel of the supersampled picture (-1: none). Nearer = further out along -x."""
    if not tris:
        return None
    S = SUPERSAMPLE
    ids = np.full((H * S, W * S), -1, np.int32)
    zb = np.full((H * S, W * S), -np.inf, np.float32)
    for n, r in enumerate(tris):
        p = r[2]
        xs = ((p[:, 2] - z0) * PPM + MARGIN - 0.5 + 0.5) * S - 0.5
        ys = ((y1 - p[:, 1]) * PPM + MARGIN - 0.5 + 0.5) * S - 0.5
        x0, x1 = max(int(np.floor(xs.min())), 0), min(int(np.ceil(xs.max())), W * S - 1)
        y0, y1_ = max(int(np.floor(ys.min())), 0), min(int(np.ceil(ys.max())), H * S - 1)
        if x1 < x0 or y1_ < y0:
            continue
        den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1_ + 1))
        a = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
        b = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
        c = 1 - a - b
        eps = -1e-4
        inside = (a >= eps) & (b >= eps) & (c >= eps)
        if not inside.any():
            continue
        depth = (a * -p[0, 0] + b * -p[1, 0] + c * -p[2, 0]).astype(np.float32)
        win = inside & (depth > zb[y0 : y1_ + 1, x0 : x1 + 1] + 1e-6)
        zb[y0 : y1_ + 1, x0 : x1 + 1][win] = depth[win]
        ids[y0 : y1_ + 1, x0 : x1 + 1][win] = n
    return ids


def draw(body, lod: int, extent, paint=(60, 60, 66), walls_on: bool = False) -> tuple[Image.Image, Image.Image]:
    navy = police._star_masks(police.vanilla_assets())[2]
    z0, z1, y0, y1 = extent
    W, H = int((z1 - z0) * PPM) + 2 * MARGIN, int((y1 - y0) * PPM) + 2 * MARGIN
    tris = []
    mirror = mirror_box(body)
    for s in body:
        n = s.name.lower()
        if n.startswith("mirror"):  # (left out of the picture: it hides the door)
            continue
        for sub in s.subsections:
            if sub.lod != lod and not (lod == 1 and sub.lod == 0):
                continue
            if (
                sub.material == "stripe_badge"
            ):  # a side graphic the game does not draw (the SVT Raptor's: the shape covered the bed's paint)
                continue
            pool = s.vertices_for(sub)
            cls = CLASS_STAR if n == "police_star" else 0
            if sub.material == "dsf_paintpanel":
                base, layer = (240, 240, 244), 2
                cls = CLASS_WHITE
            elif n == "police_star":
                base, layer = (
                    (tuple(navy), 3) if sub.material == police.panel_name(navy) else ((240, 240, 244), 4)
                )  # the navy star under its white outline and lettering
            else:
                m = fm.resolve(s, sub)
                layer = 0
                if "glass" in n or "lexan" in n:
                    base = (70, 90, 110)
                elif m.role == fm.PAINT:
                    base = paint
                    cls = CLASS_PAINT
                else:
                    base = (110, 90, 70) if n.startswith("mirror") else (95, 95, 95)
            unpainted = n == "body" and fm.resolve(s, sub).role != fm.PAINT
            for t in sub.triangles():
                p = np.array([pool[i].position for i in t])
                if (
                    unpainted
                    and mirror is not None
                    and (mirror[0] <= p.mean(0)).all()
                    and (p.mean(0) <= mirror[1]).all()
                ):
                    continue  # the mirror's base: plastic of the body round the mirror
                nrm = np.cross(p[1] - p[0], p[2] - p[0])
                ln = np.linalg.norm(nrm)
                if ln < 1e-12 or p[:, 0].mean() >= 0:  # the driver's side (-x)
                    continue
                shade = 0.55 + 0.45 * abs(nrm[0] / ln)
                wall = walls_on and cls == CLASS_PAINT and layer == 0 and abs(nrm[0] / ln) < WALL_NX
                tris.append(
                    (
                        layer,
                        float(-p[:, 0].min()),
                        p,
                        tuple(int(c * shade) for c in base),
                        cls,
                        "glass" in n or "lexan" in n,
                        wall,
                    )
                )
    img = Image.new(
        "RGB", (W * SUPERSAMPLE, H * SUPERSAMPLE), BACKGROUND
    )  # (the colour picture is drawn larger and shrunk: a shut line a fraction of a pixel wide stays a faint line, not gaps)
    kinds = Image.new("L", (W, H), 0)  # (the class picture stays one pixel to a brush cell)
    cover = Image.new(
        "L", (W * COVER, H * COVER), 0
    )  # where the white is, drawn at its true size and finer than a cell
    seam = Image.new(
        "L", (W * SUPERSAMPLE, H * SUPERSAMPLE), 0
    )  # what is on top at the colour picture's scale: 1 the car's other plastic (a seam), 2 anything else drawn
    d, dk, dc, ds = ImageDraw.Draw(img), ImageDraw.Draw(kinds), ImageDraw.Draw(cover), ImageDraw.Draw(seam)
    tris.sort(key=lambda r: (r[0], r[1]))
    placed = False
    # the car's own surface (layer 0) is depth-tested per pixel: sorting whole triangles by their centroid puts a big
    # interior triangle (the Raptor's bed liner) over the outer panel it lies behind
    base_tris = [r for r in tris if r[0] == 0]
    tris = [r for r in tris if r[0] != 0]
    ids = _visible(base_tris, W, H, z0, y1)
    if ids is not None:
        col_t = np.array([r[3] for r in base_tris] + [BACKGROUND], np.uint8)
        seam_t = np.array([(1 if (r[4] == 0 and not r[5]) else (3 if r[6] else 2)) for r in base_tris] + [0], np.uint8)
        cls_t = np.array([r[4] for r in base_tris] + [0], np.uint8)
        hit = np.where(ids < 0, len(base_tris), ids)
        img = Image.fromarray(col_t[hit])
        seam = Image.fromarray(seam_t[hit])
        kinds = Image.fromarray(cls_t[hit[SUPERSAMPLE // 2 :: SUPERSAMPLE, SUPERSAMPLE // 2 :: SUPERSAMPLE]])
        d, dk, ds = ImageDraw.Draw(img), ImageDraw.Draw(kinds), ImageDraw.Draw(seam)
    for layer, _, p, col, cls, glass, wall in tris:
        xy = [
            ((z - z0) * PPM + MARGIN - 0.5, (y1 - y) * PPM + MARGIN - 0.5) for z, y in zip(p[:, 2], p[:, 1])
        ]  # (PIL fills the pixel whose index a shape contains: a pixel is its middle, half a pixel on)
        if (
            layer >= 3 and not placed
        ):  # the white is done (the stars lie on it): a cell is white when the white covers half of it or more
            white = (
                np.asarray(cover.reduce(COVER)) >= 128
            )  # (a hairline gap between two cut triangles is a fraction of a cell: shut; a cut cell is not)
            k = np.asarray(kinds).copy()
            k[white] = CLASS_WHITE
            kinds = Image.fromarray(k)
            dk = ImageDraw.Draw(kinds)
            placed = True
        big = [((x + 0.5) * SUPERSAMPLE - 0.5, (y + 0.5) * SUPERSAMPLE - 0.5) for x, y in xy]
        d.polygon(big, fill=col)
        plastic = cls == 0 and layer == 0 and not glass
        ds.polygon(big, fill=1 if plastic else (3 if wall else 2))
        if plastic:
            ds.line([*big, big[0]], fill=1, width=1)  # (a sliver of a triangle)
        if layer == 2:
            dc.polygon([((x + 0.5) * COVER - 0.5, (y + 0.5) * COVER - 0.5) for x, y in xy], fill=255)
        else:
            dk.polygon(xy, fill=cls)
    if not placed:
        k = np.asarray(kinds).copy()
        k[np.asarray(cover.reduce(COVER)) >= 128] = CLASS_WHITE
        kinds = Image.fromarray(k)
    out = np.asarray(img.reduce(SUPERSAMPLE)).copy()
    k = np.asarray(kinds)
    for _ in range(2):  # a white cell whose colour came out paint (a hairline gap): the colour of its neighbour
        bad = (k == CLASS_WHITE) & (out.max(2) < 125)
        for axis, shift in ((1, 1), (1, -1), (0, 1), (0, -1)):
            src = np.roll(out, shift, axis=axis)
            ok = bad & (np.roll(k, shift, axis=axis) == CLASS_WHITE) & (src.max(2) >= 125)
            out[ok] = src[ok]
            bad &= ~ok
    top = np.asarray(seam) == 1
    seen = top.reshape(top.shape[0] // SUPERSAMPLE, SUPERSAMPLE, top.shape[1] // SUPERSAMPLE, SUPERSAMPLE).any(
        axis=(1, 3)
    )  # (a seam shows in a pixel when any part of it is on top)
    line = _shut_lines(seen, k) & (k != CLASS_STAR)
    walls = (
        (np.asarray(seam) == 3)
        .reshape(top.shape[0] // SUPERSAMPLE, SUPERSAMPLE, top.shape[1] // SUPERSAMPLE, SUPERSAMPLE)
        .any(axis=(1, 3))
    )
    step = max(
        1, int(WALL_REACH * PPM) // 2
    )  # (the white's reach on a coarse grid: a filter of the whole picture's size is slow)
    coarse = (
        Image.fromarray(((k == CLASS_WHITE) * 255).astype(np.uint8))
        .reduce(step)
        .point(lambda v: 255 if v else 0)
        .filter(ImageFilter.MaxFilter(5))
    )
    near = np.asarray(
        coarse.resize((k.shape[1] // step * step or step, k.shape[0] // step * step or step), Image.NEAREST)
    )
    near = (
        np.pad(near, ((0, k.shape[0] - near.shape[0]), (0, k.shape[1] - near.shape[1])))[: k.shape[0], : k.shape[1]] > 0
    )
    has_line = (
        np.asarray(Image.fromarray((line * 255).astype(np.uint8)).filter(ImageFilter.MaxFilter(13))) > 0
    )  # (a door that already has its line from the car's trim keeps just that)
    out[walls & near & ~has_line & (k != CLASS_STAR) & (k != CLASS_WHITE)] = (
        SHUT_LINE  # (still car colour for the brush: only its look changes)
    )
    out[line] = SHUT_LINE
    k = k.copy()
    k[line] = 0  # (the line is plastic, not car colour: "only the car colour" leaves it alone)
    # a pixel drawn in the paint colour is paint, whatever plastic sliver the class picture put on it (a cell beside the door line)
    k[(k == 0) & ~line & (np.abs(out.astype(int) - np.array(paint, int)).sum(2) < 12)] = CLASS_PAINT
    kinds = Image.fromarray(k)
    return Image.fromarray(out), kinds


def render(name: str, lod: int, shapes: dict | None, paint: str = "") -> dict:
    car, extent = car_of(name)
    kind = dict(police_list()).get(name.lower(), "regular")
    base = police.tweaks_for(name)
    tw = merged(name, shapes) if shapes is not None else base
    body, rep = police.apply(car.body, kind=kind, tweaks=tw)
    rgb = (
        tuple(int(paint[i : i + 2], 16) for i in (1, 3, 5))
        if re.fullmatch(r"#[0-9a-fA-F]{6}", paint or "")
        else (60, 60, 66)
    )
    img, kinds = draw(body, lod, extent, rgb, name.lower() in WALL_CARS)
    buf, kbuf = io.BytesIO(), io.BytesIO()
    img.save(buf, "PNG")
    kinds.save(kbuf, "PNG")
    return {
        "png": base64.b64encode(buf.getvalue()).decode(),
        "kinds": base64.b64encode(kbuf.getvalue()).decode(),
        "extent": extent,
        "ppm": PPM,
        "margin": MARGIN,
        "shapes": editable(tw),
        "white": rep["white_triangles"],
        "frame": rep.get("frame", {}).get("door"),
    }


def white_outline(name: str, lod: int, shapes: dict | None) -> list:
    """The outline [[z, y], ...] of the door's white on the driver's side at `lod`: the white triangles joined to the one nearest the door's middle
    (corners welded by position), their border walked into loops, the biggest loop simplified to about 1 cm."""
    from dsfforza.convert import cutout

    car, _ = car_of(name)
    kind = dict(police_list()).get(name.lower(), "regular")
    tw = merged(name, shapes) if shapes is not None else police.tweaks_for(name)
    body, rep = police.apply(car.body, kind=kind, tweaks=tw)
    door = rep["frame"]["door"]
    cz, cy = (door[0] + door[1]) / 2, (door[2] + door[3]) / 2
    tris = []
    for s_ in body:
        for sub in s_.subsections:
            if sub.material != "dsf_paintpanel" or sub.lod != lod:
                continue
            pool = s_.vertices_for(sub)
            for t in sub.triangles():
                p = np.array([pool[i].position for i in t])
                n = np.cross(p[1] - p[0], p[2] - p[0])
                if p[:, 0].mean() < 0 and n[0] < 0:  # the driver's side, facing out
                    tris.append([tuple(np.round(q[[2, 1]], 3)) for q in p])
    if not tris:
        raise ValueError("no white on the driver's side at this LOD")
    parent: dict = {}

    def find(a):
        while parent.setdefault(a, a) != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    for tri in tris:
        for a, b in zip(tri, tri[1:] + tri[:1]):
            parent[find(a)] = find(b)
    seed = min(tris, key=lambda t: (sum(q[0] for q in t) / 3 - cz) ** 2 + (sum(q[1] for q in t) / 3 - cy) ** 2)
    root = find(seed[0])
    edges: dict = {}
    for tri in tris:
        if find(tri[0]) != root:
            continue
        for a, b in zip(tri, tri[1:] + tri[:1]):
            key = (a, b) if a <= b else (b, a)
            edges[key] = edges.get(key, 0) + 1
    border = [k for k, c in edges.items() if c == 1]
    adj: dict = {}
    for a, b in border:
        adj.setdefault(a, []).append(b)
        adj.setdefault(b, []).append(a)
    loops, used = [], set()
    for a, b in border:
        if (a, b) in used:
            continue
        loop, prev, cur = [a], None, b
        used.add((a, b))
        while cur != a and len(loop) < 100000:
            loop.append(cur)
            nxt = [q for q in adj[cur] if q != prev and (cur, q) not in used and (q, cur) not in used]
            if not nxt:
                break
            used.add((cur, nxt[0]))
            prev, cur = cur, nxt[0]
        loops.append(loop)
    best = max(loops, key=lambda l: abs(cutout._area(l)))
    poly = cutout._drop_collinear(cutout._simplify([(float(z), float(y)) for z, y in best], 0.01))
    return [[round(z, 3), round(y, 3)] for z, y in poly]


def save(name: str, shapes: dict) -> None:
    path = police.LIVERY_FILE
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
    entry = data.setdefault(name.lower(), {})
    tw = merged(name, shapes)
    for key in ("fill", "clear"):
        entry[key] = [b for b in tw.get(key, []) if not b.get("cell")]
    entry["cells"] = tw.get("cells", {"fill": [], "clear": []})
    if "door_poly" in tw:
        entry["door_poly"] = [[round(z, 3), round(y, 3)] for z, y in tw["door_poly"]]
    else:
        entry.pop("door_poly", None)
    for key in ("fill", "clear"):
        entry[key] = [
            {"poly": [[round(z, 3), round(y, 3)] for z, y in b["poly"]]} if "poly" in b else b for b in entry[key]
        ]
    path.write_text(json.dumps(data), encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    def _send(self, code: int, body: bytes, ctype: str) -> None:
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path == "/":
            from dsfforza.build import port_batch

            pools = port_batch.police_pools()  # (read afresh: the list may have been edited since the server started)
            self._send(
                200,
                PAGE.replace(
                    "/*CARS*/[]", json.dumps([[n, k, pools.get(n.lower(), "regular")] for n, k in police_list()])
                ).encode(),
                "text/html; charset=utf-8",
            )
        else:
            self._send(404, b"not found", "text/plain")

    def do_POST(self):
        try:
            req = json.loads(self.rfile.read(int(self.headers.get("Content-Length", 0))))
            if self.path == "/render":
                out = render(req["car"], int(req.get("lod", 1)), req.get("shapes"), req.get("paint", ""))
            elif self.path == "/outline":
                out = {"poly": white_outline(req["car"], int(req.get("lod", 1)), req.get("shapes"))}
            elif self.path == "/save":
                save(req["car"], req["shapes"])
                out = {"saved": True}
            else:
                return self._send(404, b"not found", "text/plain")
            self._send(200, json.dumps(out).encode(), "application/json")
        except Exception as e:  # noqa: BLE001
            self._send(500, json.dumps({"error": repr(e)}).encode(), "application/json")

    def log_message(self, *args):  # quiet
        pass


PAGE = r"""<!doctype html><meta charset="utf-8"><title>Live livery editor</title>
<style>
*{box-sizing:border-box}
body{margin:0;font:14px system-ui,sans-serif;background:#1c1f24;color:#ddd;display:flex;flex-direction:column;height:100vh}
#top{display:flex;gap:10px;align-items:center;padding:8px;background:#2a2f36;flex-wrap:wrap}
button,select{background:#3a424c;color:#eee;border:1px solid #556;padding:6px 10px;border-radius:4px;cursor:pointer;font:inherit}
button:hover{background:#4a5461}button.on{background:#2f6fd0;border-color:#6af}button:disabled{opacity:.4;cursor:default}
#main{flex:1;display:flex;min-height:0}
#side{width:250px;background:#242830;padding:10px;overflow:auto;display:flex;flex-direction:column;gap:6px}
#side h4{margin:8px 0 2px;color:#9ab;font-weight:600}
.tool{text-align:left;display:block;width:100%}
.tool small{display:block;color:#aab;font-size:12px}
#view{flex:1;position:relative;min-width:0}
canvas{position:absolute;inset:0;width:100%;height:100%}
#st{padding:6px 10px;background:#2a2f36;color:#9ab;min-height:30px}
#help{color:#cdd;background:#1a3050;padding:6px 8px;border-radius:4px;font-size:13px}
.shape{display:flex;justify-content:space-between;align-items:center;padding:4px 6px;border-radius:4px;cursor:pointer;border-left:6px solid}
.shape.sel{background:#34507a}.shape:hover{background:#2d3948}
.shape button{padding:0 7px}
button.hot{background:#c77a10;border-color:#fb4}
kbd{background:#444;border-radius:3px;padding:0 4px}
</style>
<div id="top">
 <b>Car</b> <select id="car"></select><button id="load">Load car</button>
 <b>LOD</b> <select id="lod"><option>1</option><option>2</option><option>3</option><option>4</option><option>5</option></select>
 <button id="undo" title="Ctrl+Z">&#8630; Undo</button><button id="redo" title="Ctrl+Y">&#8631; Redo</button>
 <button id="apply">Apply changes (R)</button><button id="reset">Reload saved</button><button id="save" style="background:#2a7a3a">Save</button>
 <label><input type="checkbox" id="show"> show all shapes (H)</label>
 <label>car colour <select id="paint"><option value="#2ec4b6">cyan</option><option value="#e8a317">orange</option><option value="#7bd23a">green</option><option value="#d94f9a">magenta</option><option value="#3c3c42">dark (as in game)</option></select></label>
</div>
<div id="main">
 <div id="side">
  <div id="help"></div>
  <h4>Tool</h4>
  <button class="tool" data-t="edit">Select / edit<small>click a shape, drag its points</small></button>
  <button class="tool" data-t="door">Draw door outline<small>the door's exact shape</small></button>
  <button id="fromlod" style="text-align:left">Door outline from this LOD's white<small style="display:block;color:#aab;font-size:12px">uses the white you see as the door outline for ALL LODs</small></button>
  <button class="tool" data-t="fill">Draw ADD white<small>paint this area white</small></button>
  <button class="tool" data-t="clear">Draw REMOVE white<small>cut white out of this area</small></button>
  <button class="tool" data-t="brushA">Brush: paint WHITE<small>pixel-by-pixel, drag over the car</small></button>
  <button class="tool" data-t="brushC">Brush: cut white OUT<small>pixel-by-pixel</small></button>
  <button class="tool" data-t="erase">Brush: erase<small>undo brush marks under the cursor</small></button>
  <label>brush size <input type="range" id="bs" min="1" max="100" value="12"> <span id="bsv">12</span> mm</label>
  <label title="White only goes on the car's own colour, so the black door line, trim and glass are left alone"><input type="checkbox" id="po"> only the car colour</label>
  <h4>Shapes</h4><div id="list"></div>
  <h4>Keys</h4>
  <div style="font-size:12px;line-height:1.7"><kbd>Ctrl+Z</kbd> undo &nbsp; <kbd>Ctrl+Y</kbd> redo<br><kbd>Enter</kbd> / dbl-click close shape<br><kbd>Backspace</kbd> remove last point<br><kbd>Esc</kbd> cancel shape<br><kbd>Del</kbd> delete selected shape<br>brush held down + <kbd>arrow</kbd> = drag the brush one cell<br>wheel = zoom, <kbd>Space</kbd>+drag or middle-drag = pan<br>right-click a point = delete it<br>double-click an edge = add a point</div>
 </div>
 <div id="view"><canvas id="c"></canvas></div>
</div>
<div id="st"></div>
<script>
const CARS=/*CARS*/[];
const $=id=>document.getElementById(id), cv=$('c'), ctx=cv.getContext('2d');
const COL={door:'#3af',fill:'#f4f',clear:'#f44'}, NAME={door:'Door',fill:'Add white',clear:'Remove white'};
const HELP={edit:'Click a shape to select it. Drag its points to move them. Double-click an edge to add a point.',
 door:'Click along the door\'s edge, point by point. Click the first point again (or press Enter) to finish.',
 fill:'Click around the area that should be WHITE. Click the first point (or Enter) to finish.',
 clear:'Click around the area that should NOT be white. Click the first point (or Enter) to finish.',
 brushA:'Hold the mouse button and paint over what should be WHITE (0.6 mm cells: one picture pixel). Size: the slider.',brushC:'Hold the mouse button and paint over what should NOT be white.',erase:'Paint over brush marks to take them away.'};
let img=new Image(), info=null, shapes={door:null,fill:[],clear:[]}, stroke=null, tool='edit', cur=[], sel=null, drag=null, dirty=false;
let hist=[], hp=-1, busy=false, again=false, view={s:1,tx:0,ty:0}, pan=null, space=false, mouse=null;
{const o=document.createElement('option');o.value='';o.textContent='— choose a car —';$('car').appendChild(o)}
for(const [n,k,pool] of CARS){const o=document.createElement('option');o.value=n;o.textContent=n+'  ('+pool+(k!=pool&&k!='regular'&&k!='interceptor'?', '+k:'')+')';$('car').appendChild(o)}
const clone=o=>JSON.parse(JSON.stringify(o));
const CELL=0.000625;
let lastDab=null,nudge=[0,0],kd=null,kw=0,bmRef=null,bm=null,bw=0,bh=0,bi0=0,bj1=0,ov=null,ovx=null,ovd=null,ovu=null;
const colour=v=>v==1?0x96F444FF:v==2?0x964444FF:0;
function initBm(){bw=Math.round((info.extent[1]-info.extent[0])/CELL);bh=Math.round((info.extent[3]-info.extent[2])/CELL);bi0=Math.round(info.extent[0]/CELL);bj1=Math.round(info.extent[3]/CELL)-1;
 bm=new Uint8Array(bw*bh);ov=document.createElement('canvas');ov.width=bw;ov.height=bh;ovx=ov.getContext('2d');ovd=ovx.createImageData(bw,bh);ovu=new Uint32Array(ovd.data.buffer)}
function loadRuns(runs){bm.fill(0);ovu.fill(0);for(const [name,t] of [['fill',1],['clear',2]])for(const [j,i0,i1] of (runs&&runs[name])||[]){const row=bj1-j;if(row<0||row>=bh)continue;
 for(let i=i0;i<=i1;i++){const col=i-bi0;if(col<0||col>=bw)continue;bm[row*bw+col]=t;ovu[row*bw+col]=colour(t)}}ovx.putImageData(ovd,0,0)}
function toRuns(){const out={fill:[],clear:[]};if(!bm)return out;for(let row=0;row<bh;row++){let s=0,t=0;const base=row*bw;
 for(let col=0;col<=bw;col++){const v=col<bw?bm[base+col]:0;if(v!=t){if(t)out[t==1?'fill':'clear'].push([bj1-row,bi0+s,bi0+col-1]);s=col;t=v}}}return out}
function snapObj(){return {door:shapes.door,fill:shapes.fill,clear:shapes.clear,runs:toRuns()}}
function loadSnap(str){const o=JSON.parse(str);shapes={door:o.door,fill:o.fill,clear:o.clear};loadRuns(o.runs)}
function payload(){return snapObj()}
function snap(){hist=hist.slice(0,hp+1);hist.push(JSON.stringify(snapObj()));hp=hist.length-1;btns()}
function btns(){$('undo').disabled=!(cur.length||hp>0);$('redo').disabled=hp>=hist.length-1}
let pending=false;
function setPending(v){pending=v;$('apply').classList.toggle('hot',v);$('apply').textContent=v?'Apply changes (R) ●':'Apply changes (R)'}
function commit(){dirty=true;snap();setPending(true);listUI();paint();$('st').textContent='changes not applied yet - press Apply changes (R) to redraw the car with them'}
function undo(){if(cur.length){cur.pop();paint();btns();return}if(hp>0){hp--;loadSnap(hist[hp]);sel=null;dirty=true;setPending(true);paint();listUI();btns()}}
function redo(){if(hp<hist.length-1){hp++;loadSnap(hist[hp]);sel=null;dirty=true;setPending(true);paint();listUI();btns()}}
$('undo').onclick=undo;$('redo').onclick=redo;
function setTool(t){tool=t;cur=[];document.querySelectorAll('.tool').forEach(b=>b.classList.toggle('on',b.dataset.t==t));$('help').textContent=HELP[t];cv.style.cursor=t=='edit'?'default':'crosshair';stroke=null;paint()}
document.querySelectorAll('.tool').forEach(b=>b.onclick=()=>setTool(b.dataset.t));
function shapeList(){const a=[];if(shapes.door)a.push({k:'door',i:null,s:shapes.door});shapes.fill.forEach((s,i)=>a.push({k:'fill',i,s}));shapes.clear.forEach((s,i)=>a.push({k:'clear',i,s}));return a}
function getS(h){return h.k=='door'?shapes.door:shapes[h.k][h.i]}
function same(a,b){return a&&b&&a.k==b.k&&a.i==b.i}
function listUI(){const L=$('list');L.innerHTML='';const a=shapeList();if(!a.length)L.textContent='(none yet)';
 a.forEach(h=>{const d=document.createElement('div');d.className='shape'+(same(h,sel)?' sel':'');d.style.borderColor=COL[h.k];
  d.innerHTML='<span>'+NAME[h.k]+(h.i!==null?' '+(h.i+1):'')+' <small>('+h.s.length+' pts)</small></span>';
  const x=document.createElement('button');x.textContent='\u2715';x.title='delete';x.onclick=e=>{e.stopPropagation();delShape(h)};d.appendChild(x);
  d.onclick=()=>{sel=h;setTool('edit');listUI();paint()};L.appendChild(d)})}
function delShape(h){if(h.k=='door')shapes.door=null;else shapes[h.k].splice(h.i,1);sel=null;commit()}
const toPx=(z,y)=>[(z-info.extent[0])*info.ppm+info.margin,(info.extent[3]-y)*info.ppm+info.margin];
const toM=(x,y)=>[(x-info.margin)/info.ppm+info.extent[0],info.extent[3]-(y-info.margin)/info.ppm];
const scr=(z,y)=>{const [x,yy]=toPx(z,y);return [x*view.s+view.tx,yy*view.s+view.ty]};
function unscr(sx,sy){return toM((sx-view.tx)/view.s,(sy-view.ty)/view.s).map(v=>Math.round(v*100000)/100000)}
function trace(pts,close){pts.forEach((p,i)=>{const [x,y]=scr(p[0],p[1]);i?ctx.lineTo(x,y):ctx.moveTo(x,y)});if(close)ctx.closePath()}
function paint(){const r=cv.getBoundingClientRect();if(cv.width!=r.width||cv.height!=r.height){cv.width=r.width;cv.height=r.height}
 ctx.setTransform(1,0,0,1,0,0);ctx.fillStyle='#1c1f24';ctx.fillRect(0,0,cv.width,cv.height);if(!info||!img.complete)return;
 ctx.imageSmoothingEnabled=view.s<2;ctx.drawImage(img,view.tx,view.ty,img.width*view.s,img.height*view.s);
 const all=$('show').checked;
 const brushing=tool.startsWith('brush')||tool=='erase';
 if((all||brushing)&&bm){ctx.imageSmoothingEnabled=false;ctx.drawImage(ov,view.tx+info.margin*view.s,view.ty+info.margin*view.s,bw*view.s,bh*view.s)}
 shapeList().forEach(h=>{const on=same(h,sel);if(!on&&!all)return;ctx.beginPath();trace(h.s,true);ctx.fillStyle=COL[h.k]+(on?'44':'22');ctx.fill();ctx.strokeStyle=COL[h.k];ctx.lineWidth=on?3:1.5;ctx.stroke();
  h.s.forEach(p=>{const [x,y]=scr(p[0],p[1]);ctx.fillStyle=on?'#fff':COL[h.k];ctx.fillRect(x-(on?4:2.5),y-(on?4:2.5),on?8:5,on?8:5)})});
 if(mouse&&(tool.startsWith('brush')||tool=='erase')){ctx.beginPath();ctx.arc(mouse[0],mouse[1],+$('bs').value/1000*info.ppm*view.s,0,7);ctx.strokeStyle='#fff';ctx.lineWidth=1;ctx.stroke()}
 if(cur.length){ctx.beginPath();trace(cur,false);if(mouse){ctx.lineTo(mouse[0],mouse[1])}ctx.strokeStyle=COL[tool];ctx.lineWidth=2;ctx.setLineDash([6,4]);ctx.stroke();ctx.setLineDash([]);
  cur.forEach((p,i)=>{const [x,y]=scr(p[0],p[1]);ctx.fillStyle=i?COL[tool]:'#fff';ctx.beginPath();ctx.arc(x,y,i?4:7,0,7);ctx.fill()})}}
function fit(){const r=cv.getBoundingClientRect();if(!info)return;view.s=Math.min(r.width/img.width,r.height/img.height);view.tx=(r.width-img.width*view.s)/2;view.ty=(r.height-img.height*view.s)/2}
async function post(url,body){const r=await fetch(url,{method:'POST',body:JSON.stringify(body)});return r.json()}
async function render(first){if(!window._car)return;if(busy){again=true;return}busy=true;setPending(false);$('st').textContent='converting the car again…';const t=performance.now();
 const req=bm?bm.slice():null;const r=await post('/render',{car:window._car,lod:+$('lod').value,shapes:first?null:payload(),paint:$('paint').value});busy=false;
 if(r.error){$('st').textContent='error: '+r.error;return}
 const firstLoad=!info||first;info=r;if(first){shapes={door:r.shapes.door,fill:r.shapes.fill,clear:r.shapes.clear};initBm();loadRuns(r.shapes.runs);hist=[JSON.stringify(snapObj())];hp=0;sel=null;listUI();btns()}
 bmRef=first?bm.slice():req;loadKinds(r.kinds);
 img.onload=()=>{if(firstLoad)fit();paint();$('st').textContent=r.white+' white triangles  |  '+((performance.now()-t)/1000).toFixed(1)+' s  |  '+(dirty?'UNSAVED changes':'saved')};
 img.src='data:image/png;base64,'+r.png;if(again){again=false;render()}}
function pos(e){const b=cv.getBoundingClientRect();return [e.clientX-b.left,e.clientY-b.top]}
function vertexAt(x,y){for(const h of shapeList()){for(let j=0;j<h.s.length;j++){const [px,py]=scr(h.s[j][0],h.s[j][1]);if(Math.hypot(px-x,py-y)<9)return {...h,j}}}return null}
function inside(poly,x,y){let c=false;const P=poly.map(p=>scr(p[0],p[1]));for(let i=0,j=P.length-1;i<P.length;j=i++){if((P[i][1]>y)!=(P[j][1]>y)&&x<(P[j][0]-P[i][0])*(y-P[i][1])/(P[j][1]-P[i][1])+P[i][0])c=!c}return c}
function edgeAt(x,y){for(const h of shapeList()){const n=h.s.length;for(let i=0;i<n;i++){const a=scr(...h.s[i]),b=scr(...h.s[(i+1)%n]);const dx=b[0]-a[0],dy=b[1]-a[1];const l=dx*dx+dy*dy||1;let t=((x-a[0])*dx+(y-a[1])*dy)/l;t=Math.max(0,Math.min(1,t));if(Math.hypot(a[0]+t*dx-x,a[1]+t*dy-y)<7)return {...h,j:i+1}}}return null}
function loadKinds(b64){const k=new Image();k.onload=()=>{const c=document.createElement('canvas');c.width=kw=k.width;c.height=k.height;const x=c.getContext('2d');x.drawImage(k,0,0);const d=x.getImageData(0,0,kw,k.height).data;kd=new Uint8Array(kw*k.height);for(let i=0;i<kd.length;i++)kd[i]=d[i*4]};k.src='data:image/png;base64,'+b64}
// a brush cell that changes nothing is skipped: white where the car is white already (or on the star), a cut where there is no white; judged on the picture as last drawn, from cells that were not marked then
function noop(r,c,v){if(!kd||!bmRef||v==0)return false;const k=r*bw+c,m=info.margin,q=kd[(r+m)*kw+c+m];
 if(v==1&&$('po').checked&&!(q==60||(q==120&&bm[k]==2&&!bmRef[k])))return true; // (only the car colour: not the door line, trim or glass; a cut made since the last Apply still shows white there)
 if(bmRef[k]||bm[k])return false;return q==240||(v==1?q==120:q!=120)}
function dab(x,y){lastDab=[x,y];const [z,yy]=unscr(x,y);const col0=(z-info.extent[0])/CELL,row0=(info.extent[3]-yy)/CELL;const R=Math.max(.5,+$('bs').value/1000/CELL);
 const v=tool=='erase'?0:tool=='brushA'?1:2;const c0=Math.max(0,Math.floor(col0-R)),c1=Math.min(bw-1,Math.ceil(col0+R)),r0=Math.max(0,Math.floor(row0-R)),r1=Math.min(bh-1,Math.ceil(row0+R));let ch=false;
 for(let r=r0;r<=r1;r++)for(let c=c0;c<=c1;c++){if(Math.hypot(c+.5-col0,r+.5-row0)>R&&!(c==Math.floor(col0)&&r==Math.floor(row0)))continue;const k=r*bw+c;if(bm[k]!=v&&!noop(r,c,v)){bm[k]=v;ovu[k]=colour(v);ch=true}}
 if(ch){ovx.putImageData(ovd,0,0,c0,r0,c1-c0+1,r1-r0+1);if(stroke)stroke.changed=true}paint()}
$('fromlod').onclick=async()=>{if(!info||!window._car)return;$('st').textContent='taking the outline…';const r=await post('/outline',{car:window._car,lod:+$('lod').value,shapes:payload()});
 if(r.error){$('st').textContent='error: '+r.error;return}shapes.door=r.poly;sel={k:'door',i:null};commit()};
$('bs').oninput=()=>{$('bsv').textContent=$('bs').value;paint()};
cv.onmousedown=e=>{if(!info)return;const [x,y]=pos(e);if(e.button==1||(e.button==0&&space)){pan={x,y,tx:view.tx,ty:view.ty};return}
 if(!info)return;
 if(e.button==0&&tool.startsWith('brush')||tool=='erase'&&e.button==0){stroke={changed:false};nudge=[0,0];dab(x,y);return}
 if(e.button==2){const v=vertexAt(x,y);if(v){const s=getS(v);if(s.length>3){s.splice(v.j,1);commit()}else delShape(v)}return}
 if(e.button!=0)return;
 if(tool=='edit'){const v=vertexAt(x,y);if(v){sel={k:v.k,i:v.i};drag={...v,moved:false};listUI();paint();return}
  const hit=shapeList().reverse().find(h=>inside(h.s,x,y));sel=hit?{k:hit.k,i:hit.i}:null;listUI();paint();return}
 if(cur.length>=3){const [fx,fy]=scr(cur[0][0],cur[0][1]);if(Math.hypot(fx-x,fy-y)<10){closeShape();return}}
 cur.push(unscr(x,y));btns();paint()};
cv.onmousemove=e=>{const [x,y]=pos(e);mouse=[x,y];if(!stroke&&!pan&&!drag&&(tool.startsWith('brush')||tool=='erase'))paint();
 if(pan){view.tx=pan.tx+x-pan.x;view.ty=pan.ty+y-pan.y;paint();return}
 if(stroke){mouse=[x+nudge[0],y+nudge[1]];dab(mouse[0],mouse[1]);return}
 if(drag){getS(drag)[drag.j]=unscr(x,y);drag.moved=true;paint();return}
 if(cur.length)paint()};
window.onmouseup=()=>{pan=null;nudge=[0,0];if(stroke){const c=stroke.changed;stroke=null;if(c)commit()}if(drag){const m=drag.moved;drag=null;if(m)commit()}};
cv.oncontextmenu=e=>e.preventDefault();
cv.ondblclick=e=>{const [x,y]=pos(e);if(tool=='edit'){const h=edgeAt(x,y);if(h){getS(h).splice(h.j,0,unscr(x,y));sel={k:h.k,i:h.i};commit()}return}
 cur.pop();closeShape()};
cv.onwheel=e=>{e.preventDefault();const [x,y]=pos(e);const f=e.deltaY<0?1.2:1/1.2;const ns=Math.max(.2,Math.min(30,view.s*f));view.tx=x-(x-view.tx)*ns/view.s;view.ty=y-(y-view.ty)*ns/view.s;view.s=ns;paint()};
function closeShape(){if(cur.length<3){cur=[];paint();return}
 if(tool=='door'){shapes.door=cur;sel={k:'door',i:null}}else{shapes[tool].push(cur);sel={k:tool,i:shapes[tool].length-1}}
 cur=[];setTool('edit');commit()}
document.onkeydown=e=>{if(e.target.tagName=='SELECT')return;
 if(e.code=='Space'){space=true;e.preventDefault();return}
 if(e.ctrlKey&&e.key.toLowerCase()=='z'&&!e.shiftKey){undo();e.preventDefault()}
 else if(e.ctrlKey&&(e.key.toLowerCase()=='y'||(e.key.toLowerCase()=='z'&&e.shiftKey))){redo();e.preventDefault()}
 else if(e.key=='Enter'&&cur.length)closeShape();
 else if(e.key=='Escape'){cur=[];paint()}
 else if(e.key=='Backspace'&&cur.length){cur.pop();btns();paint()}
 else if((e.key=='Delete'||e.key=='Backspace')&&sel&&!cur.length)delShape(sel);
 else if(stroke&&lastDab&&e.key.startsWith('Arrow')){ // (holding the mouse down: an arrow key drags the brush one cell that way, and the mouse carries on from there)
  const [a,b]=scr(0,0),[c,d]=scr(CELL,CELL),st=Math.max(1,Math.abs(c-a));const dx=e.key=='ArrowLeft'?-st:e.key=='ArrowRight'?st:0,dy=e.key=='ArrowUp'?-st:e.key=='ArrowDown'?st:0;
  if(dx||dy){nudge=[nudge[0]+dx,nudge[1]+dy];mouse=[lastDab[0]+dx,lastDab[1]+dy];dab(mouse[0],mouse[1])}e.preventDefault()}
 else if(e.key.toLowerCase()=='r'&&!e.ctrlKey){render()}
 else if(e.key.toLowerCase()=='h'){$('show').checked=!$('show').checked;paint()}};
document.onkeyup=e=>{if(e.code=='Space')space=false};
$('show').onchange=paint;
$('reset').onclick=()=>{if(dirty&&!confirm('Throw away your unsaved changes?'))return;dirty=false;cur=[];render(true)};
$('save').onclick=async()=>{if(!window._car){$('st').textContent='no car loaded';return}const r=await post('/save',{car:window._car,shapes:payload()});dirty=false;$('st').textContent=r.error?'save failed: '+r.error:'SAVED to police-livery.json (the next police build uses it)'};
$('load').onclick=()=>{const n=$('car').value;if(!n){$('st').textContent='choose a car first';return}if(dirty&&!confirm('Unsaved changes on the car now loaded will be lost. Continue?'))return;window._car=n;dirty=false;cur=[];info=null;render(true)};
$('apply').onclick=()=>render();$('lod').onchange=()=>render();$('paint').onchange=()=>render();
window.onresize=()=>{paint()};window.onbeforeunload=()=>dirty?'unsaved':undefined;
window._car=null;setTool('edit');$('st').textContent='choose a car, then press Load car';
</script>
"""


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port", type=int, default=8765)
    args = ap.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    with contextlib.suppress(KeyboardInterrupt):
        server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
