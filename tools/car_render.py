"""Software renders of a Forza car as the converter reads it (research previews, not game screenshots).

    PYTHONPATH=src python tools/car_render.py FOR_ShelbyGT500_10 out/previews/gt500 --views front side back
        [--paint #ffffff] [--stripe #3c3c40] [--parts hoodd wingf skirtLb skirtRb] [--no-parts hooda winga]

Orthographic z-buffer, one flat shade per pixel; paint triangles take the stripe colour where the car's own stripe
mask (the `nodamage` atlas alpha, as stripes.py reads it) is set; other materials sample the car's atlases.
Views: front, side, back, front34, rear34 (azimuth from the nose, degrees: 0 / 90 / 180 / 35 / 145).
"""

from __future__ import annotations

import argparse
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

from dsfforza.convert import forza2dsf
from dsfforza.convert import forza_materials as fm

VIEWS = {"front": 0.0, "front34": 35.0, "side": 90.0, "rear34": 145.0, "back": 180.0}
SS = 2  # supersampling
LIGHT = np.array([0.35, 0.8, 0.45]) / np.linalg.norm([0.35, 0.8, 0.45])
GLASS = (14, 20, 28)
TRIM = (26, 26, 28)
CHROME = (205, 205, 210)
TYRE = (22, 22, 24)
BACKGROUND = (176, 184, 192)


def hexrgb(s: str) -> tuple[int, int, int]:
    s = s.lstrip("#")
    return int(s[0:2], 16), int(s[2:4], 16), int(s[4:6], 16)


def pick_sections(car, add=(), drop=()):
    """The vanilla body plus `add` (variant sections such as hoodd) minus `drop` (hooda...)."""
    by_name = {s.name: s for s in car.sections}
    keep = {s.name: s for s in car.body}
    for n in drop:
        keep.pop(n, None)
    for n in add:
        keep[n] = by_name[n]
    return list(keep.values())


class Scene:
    """Triangles of the chosen sections (lod 1), with what shading them needs."""

    def __init__(self, car, sections, wheel_rim=(60, 60, 64), variant=None, skip=None, lod=1):
        self.atlases = fm.AtlasCache(car.folder)
        self.variant = variant
        self.car = car
        self.lod = lod  # the level of detail drawn (1: the finest)
        self.sections = sections
        self.skip = skip  # (section name, subsection material, triangle centroid) -> True: leave the triangle out
        self.fam_ids: dict = {}
        self.tex: list = []
        pos, nrm, uv, meta, rgb = [], [], [], [], []
        self.names: list = []
        for s in sections:
            self._add(s, s.name, None, pos, nrm, uv, meta, rgb)
        self.wheel_rim = wheel_rim
        self.pos, self.nrm, self.uv = np.array(pos, np.float32), np.array(nrm, np.float32), np.array(uv, np.float32)
        self.meta, self.rgb = np.array(meta, np.int16), np.array(rgb, np.float32)
        self.car = car

    def family(self, fam):
        if fam is None:
            return -1
        if fam not in self.fam_ids:
            try:
                w, h, px = self.atlases.get(fam)
                if self.variant and fam == fm.NODAMAGE:
                    from dsfforza.convert import designs, stripe_text

                    px = stripe_text.patched(
                        designs.Context(designs.resolve(self.car.name, self.variant)), fam, w, h, px
                    )
                    if self.variant == "jack":
                        arr = np.frombuffer(bytes(px), np.uint8).reshape(h, w, 4).copy()
                        arr[..., 3] = stripe_text.jack_3d(arr[..., 3], self.sections)
                        px = bytearray(arr.tobytes())
                self.tex.append(np.frombuffer(bytes(px), np.uint8).reshape(h, w, 4))
                self.fam_ids[fam] = len(self.tex) - 1
            except (FileNotFoundError, OSError):
                self.fam_ids[fam] = -1
        return self.fam_ids[fam]

    # role codes
    PAINT, TEXT, FLAT, GLASS, CHROME, TIRE, RIM, INNER, SKIP, BANNER = range(
        10
    )  # BANNER: the cabin's sun banner strip, drawn unlit in its artwork's colours

    def _add(self, s, name, xform, pos, nrm, uv, meta, rgb):
        for sub in s.subsections:
            if sub.lod != self.lod:
                continue
            tech = sub.material.lower()
            if tech.startswith("dsf_panel~"):  # a flat opaque cell the converter makes (the windscreen's sun banner)
                hexed = tech.split("~")[1]
                col = tuple(int(hexed[k : k + 2], 16) for k in (0, 2, 4))
                pool = s.vertices_for(sub)
                for t in sub.triangles():
                    vs = [pool[i] for i in t]
                    p = [v.position for v in vs]
                    pos.append(p)
                    nrm.append([v.normal for v in vs])
                    uv.append([(0.0, 0.0)] * 3)
                    meta.append((self.FLAT, -1))
                    self.names.append(name)
                    rgb.append(col)
                continue
            m = fm.resolve(s, sub)
            role = str(m.role)
            n = name.lower()
            col = (0, 0, 0)
            code = self.FLAT
            if role == "skip" or tech.startswith(("blur", "shadow")):
                continue
            if "glass" in n or "lexan" in n or (role == "glass" and "detail" not in tech):
                code, col = self.GLASS, GLASS
            elif role == "paint":
                code = self.PAINT
            elif role == "chrome":
                code, col = self.CHROME, CHROME
            elif role == "tyre":
                code = {"tire": self.TIRE, "tyre": self.TIRE, "rim": self.RIM, "inner_rim": self.INNER}.get(
                    tech, self.INNER
                )
            elif m.kind == "swatch":
                c = m.colour
                code, col = self.FLAT, tuple(int(v) for v in (c[:3] if c else TRIM))
            elif m.kind == "tiling":
                code, col = self.FLAT, TRIM
            elif tech == "interior_banner" and m.family:
                code = self.BANNER
            elif m.kind == "textured" and m.family:
                code = self.TEXT
            else:
                code, col = self.FLAT, TRIM
            fid = self.family(m.family) if m.family else -1
            pool = s.vertices_for(sub)
            for t in sub.triangles():
                vs = [pool[i] for i in t]
                p = [v.position for v in vs]
                if self.skip and self.skip(name, tech, np.mean(p, axis=0)):
                    continue
                nn = [v.normal for v in vs]
                if xform is not None:
                    p, nn = xform(p, nn)
                pos.append(p)
                nrm.append(nn)
                uv.append([m.uv(v.uv0) for v in vs])
                meta.append((code, fid))
                self.names.append(name)
                rgb.append(col)


def transform(rot, sign):
    """Wheel placement: `sign` -1 mirrors it to the other side."""

    def f(p, n):
        out_p = [rot(np.array(q) * np.array([sign, 1, 1])) for q in p]
        out_n = [rot(np.array(q) * np.array([sign, 1, 1]), vec=True) for q in n]
        if sign < 0:
            out_p[1], out_p[2] = out_p[2], out_p[1]
            out_n[1], out_n[2] = out_n[2], out_n[1]
        return [tuple(q) for q in out_p], [tuple(q) for q in out_n]

    return f


def add_wheels(scene: Scene, car, front_sign: float, hub_y: float):
    dims = forza2dsf.car_dims(car)
    half = dims.wheelbase / 2
    x = dims.track_outer / 2 - dims.tyre_width / 2
    pos, nrm, uv, meta, rgb = [], [], [], [], []
    for sec in car.wheel:
        for zsign in (front_sign, -front_sign):
            for side in (1, -1):
                off = np.array([side * x, hub_y, dims.mid_z + zsign * half])

                def rot(q, vec=False, off=off):
                    return q if vec else q + off

                scene._add(sec, "wheel", transform(rot, side), pos, nrm, uv, meta, rgb)
    scene.pos = np.concatenate([scene.pos, np.array(pos, np.float32)])
    scene.nrm = np.concatenate([scene.nrm, np.array(nrm, np.float32)])
    scene.uv = np.concatenate([scene.uv, np.array(uv, np.float32)])
    scene.meta = np.concatenate([scene.meta, np.array(meta, np.int16)])
    scene.rgb = np.concatenate([scene.rgb, np.array(rgb, np.float32)])
    scene.names = np.array(scene.names)


def rasterise(scene: Scene, az: float, scale: float, front_sign: float):
    a = math.radians(az)
    cam = np.array([math.sin(a), 0.0, front_sign * math.cos(a)])  # towards the camera
    up = np.array([0.0, 1.0, 0.0])
    right = np.cross(up, cam)
    right /= np.linalg.norm(right)
    P = scene.pos.reshape(-1, 3)
    lo, hi = P.min(0), P.max(0)
    ctr = (lo + hi) / 2
    X = (P - ctr) @ right
    Y = (P - ctr) @ up
    D = (P - ctr) @ cam
    pad = 30
    W = int((X.max() - X.min()) * scale) + 2 * pad
    H = int((Y.max() - Y.min()) * scale) + 2 * pad
    sx = ((X - X.min()) * scale + pad) * SS
    sy = ((Y.max() - Y) * scale + pad) * SS
    sx, sy, D = sx.reshape(-1, 3), sy.reshape(-1, 3), D.reshape(-1, 3)
    w, h = W * SS, H * SS
    zb = np.full((h, w), -np.inf, np.float32)
    ids = np.full((h, w), -1, np.int32)
    ba = np.zeros((h, w), np.float32)
    bb = np.zeros((h, w), np.float32)
    for n in range(len(sx)):
        xs, ys, ds = sx[n], sy[n], D[n]
        x0, x1 = max(int(xs.min()), 0), min(int(xs.max()) + 1, w - 1)
        y0, y1 = max(int(ys.min()), 0), min(int(ys.max()) + 1, h - 1)
        if x1 < x0 or y1 < y0:
            continue
        den = (ys[1] - ys[2]) * (xs[0] - xs[2]) + (xs[2] - xs[1]) * (ys[0] - ys[2])
        if abs(den) < 1e-9:
            continue
        gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1))
        a_ = ((ys[1] - ys[2]) * (gx - xs[2]) + (xs[2] - xs[1]) * (gy - ys[2])) / den
        b_ = ((ys[2] - ys[0]) * (gx - xs[2]) + (xs[0] - xs[2]) * (gy - ys[2])) / den
        c_ = 1 - a_ - b_
        inside = (a_ >= -1e-4) & (b_ >= -1e-4) & (c_ >= -1e-4)
        if not inside.any():
            continue
        z = (a_ * ds[0] + b_ * ds[1] + c_ * ds[2]).astype(np.float32)
        sl = (slice(y0, y1 + 1), slice(x0, x1 + 1))
        win = inside & (z > zb[sl] + 1e-6)
        zb[sl][win] = z[win]
        ids[sl][win] = n
        ba[sl][win] = a_[win]
        bb[sl][win] = b_[win]
    return ids, ba, bb, cam, (W, H)


def shade(scene: Scene, ids, ba, bb, cam, paint, stripe, extra=None):
    h, w = ids.shape
    out = np.empty((h, w, 3), np.float32)
    out[:] = BACKGROUND
    ok = ids >= 0
    tid = ids[ok]
    a, b = ba[ok][:, None], bb[ok][:, None]
    c = 1 - a - b
    uv = a * scene.uv[tid, 0] + b * scene.uv[tid, 1] + c * scene.uv[tid, 2]
    nrm = a * scene.nrm[tid, 0] + b * scene.nrm[tid, 1] + c * scene.nrm[tid, 2]
    nrm /= np.maximum(np.linalg.norm(nrm, axis=1, keepdims=True), 1e-9)
    facing = nrm @ cam
    nrm = np.where(facing[:, None] < 0, -nrm, nrm)
    code, fid = scene.meta[tid, 0], scene.meta[tid, 1]
    col = scene.rgb[tid].copy()
    paint, stripe = np.array(paint, np.float32), np.array(stripe, np.float32)
    np.zeros(len(tid), np.float32)
    P = code == Scene.PAINT
    base = np.where(P[:, None], paint, col)
    for f, tex in enumerate(scene.tex):
        sel = fid == f
        if not sel.any():
            continue
        th, tw = tex.shape[:2]
        px = tex[(np.clip(uv[sel, 1], 0, 0.9999) * th).astype(int), (np.clip(uv[sel, 0], 0, 0.9999) * tw).astype(int)]
        idx = np.nonzero(sel)[0]
        pm = P[idx]
        # paint: stripe where the mask (alpha) is set
        if pm.any():
            base[idx[pm]] = np.where((px[pm, 3] >= 128)[:, None], stripe, paint)
        bm = code[idx] == Scene.BANNER  # (the alpha is the paint mask's here, not opacity)
        if bm.any():
            base[idx[bm]] = px[bm][:, :3].astype(np.float32)
        tm = code[idx] == Scene.TEXT
        if tm.any():
            rgba = px[tm]
            vis = rgba[:, 3] >= 100
            c3 = np.where(vis[:, None], rgba[:, :3].astype(np.float32), np.array(TRIM, np.float32))
            base[idx[tm]] = c3
    rim = np.array(scene.wheel_rim, np.float32)
    base[code == Scene.RIM] = rim
    base[code == Scene.INNER] = rim * 0.55
    base[code == Scene.TIRE] = np.array(TYRE, np.float32)
    if extra is not None:
        wpos = a * scene.pos[tid, 0] + b * scene.pos[tid, 1] + c * scene.pos[tid, 2]
        base = extra(base, tid, wpos, scene)
    lam = np.clip(nrm @ LIGHT, 0, 1)
    sky = 0.5 + 0.5 * nrm[:, 1]
    lit = 0.30 + 0.55 * lam + 0.15 * sky
    lit = np.where(code == Scene.BANNER, 1.0, lit)
    spec = (
        np.clip(
            (nrm @ LIGHT) * 0 + np.maximum(0, np.sum((2 * (nrm @ LIGHT)[:, None] * nrm - LIGHT) * cam, axis=1)), 0, 1
        )
        ** 24
    )
    shine = np.where((code == Scene.PAINT) | (code == Scene.CHROME) | (code == Scene.GLASS), 1.0, 0.15)
    px = base * lit[:, None] + 255 * 0.28 * (spec * shine)[:, None]
    # glossy paint: the sky shows at grazing angles
    graze = (1 - np.clip(np.abs(nrm @ cam), 0, 1)) ** 3
    px = px + (np.array([200, 215, 235]) - px) * (0.25 * graze * shine)[:, None]
    out[ok] = px
    return np.clip(out, 0, 255).astype(np.uint8)


def render(
    media: str,
    views,
    out_dir: Path,
    paint,
    stripe,
    add=(),
    drop=(),
    rim=(60, 60, 64),
    scale=320,
    extra=None,
    tag="",
    variant=None,
    skip=None,
    banner=False,
    lod=1,
    snake=False,
    jack=False,
):
    car = forza2dsf.load_car(
        Path(f"out/cache/fm4/{media}") if Path(f"out/cache/fm4/{media}").exists() else Path(f"out/cache/fh1/{media}"),
        media.lower(),
    )
    sections = pick_sections(car, add, drop)
    if banner:  # the converter's windscreen sun banner (glass.windscreen_banner), as the conversion applies it
        from dsfforza.convert import glass as _glass

        share = _glass.banner_share(car.folder.name)
        if share:
            sections = _glass.banner_strip(sections)
    if snake:  # the Super Snake's badges as the converter builds them (super_snake.apply)
        from dsfforza.convert import super_snake

        sections = super_snake.apply(sections)
    if jack:  # the converter's own steps for Jack Rourke's car (convert/variants.py): the black front panel with its lettering, the white body
        from dsfforza.convert import super_snake

        sections = super_snake.whiten_body(super_snake.front_panel(sections))
    scene = Scene(car, sections, rim, variant, skip, lod)
    nose = np.mean(
        [
            v.position[2]
            for s in car.sections
            if s.name == "bumperFa"
            for sub in s.subsections
            if sub.lod == 1
            for v in s.vertices_for(sub)
        ]
    )
    front_sign = 1.0 if nose > 0 else -1.0
    ys = scene.pos.reshape(-1, 3)[:, 1]
    dims = forza2dsf.car_dims(car)
    add_wheels(scene, car, front_sign, float(ys.min()) + dims.radius)
    out_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for v in views:
        ids, ba, bb, cam, (W, H) = rasterise(scene, VIEWS[v], scale, front_sign)
        img = shade(scene, ids, ba, bb, cam, paint, stripe, extra)
        im = Image.fromarray(img).resize((W, H), Image.LANCZOS)
        p = out_dir / f"{media}{tag}_{v}.png"
        im.save(p)
        paths.append(p)
        print(p, im.size, flush=True)
    return paths


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("media")
    ap.add_argument("out", type=Path)
    ap.add_argument("--views", nargs="+", default=["front", "side", "back"], choices=list(VIEWS))
    ap.add_argument("--paint", default="#2a6fc4")
    ap.add_argument("--stripe", default="#f0f0f0")
    ap.add_argument("--parts", nargs="*", default=[])
    ap.add_argument("--no-parts", nargs="*", default=[])
    ap.add_argument("--rim", default="#3c3c40")
    ap.add_argument("--scale", type=int, default=320)
    ap.add_argument("--variant", default=None, help="stripe_text variant (sharp, supersnake)")
    ap.add_argument("--tag", default="")
    a = ap.parse_args(argv)
    render(
        a.media,
        a.views,
        a.out,
        hexrgb(a.paint),
        hexrgb(a.stripe),
        a.parts,
        a.no_parts,
        hexrgb(a.rim),
        a.scale,
        None,
        a.tag,
        a.variant,
    )


if __name__ == "__main__":
    sys.exit(main())
