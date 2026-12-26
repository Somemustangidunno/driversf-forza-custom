"""A car's livery from what its white looks like: the brush cells of police-livery.json turned into a few polygons.

    PYTHONPATH=src python tools/livery_vectorise.py acu_tsx_10 [--tol 0.0015] [--save out.json]

The white the livery gives the driver's side (police.apply, the finest LOD) is drawn into a picture one brush cell to a pixel; its outlines become `fill`
polygons (the white's outer edges) and `clear` polygons (its holes: the handle, the window line ...), simplified to `tol` metres. The result is the entry
a livery would have had if it had been drawn with shapes: some hundreds of triangles instead of tens of thousands. The cells and the door outline
are not carried over (the door finder white and these shapes make the same white again).
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).parent))
import livery_live as L

from dsfforza.convert import cutout, police


def white_mask(name: str, tweaks: dict | None = None):
    """(mask, i0, j1): the driver's side white at the finest LOD as a picture, one cell a pixel, row 0 the highest."""
    car, _ = L.car_of(name)
    kind = dict(L.police_list()).get(name.lower(), "regular")
    body, _rep = police.apply(car.body, kind=kind, tweaks=tweaks if tweaks is not None else police.tweaks_for(name))
    tris = []
    for s in body:
        for sub in s.subsections:
            if sub.material != "dsf_paintpanel" or sub.lod != 1:
                continue
            pool = s.vertices_for(sub)
            for t in sub.triangles():
                p = np.array([pool[i].position for i in t])
                n = np.cross(p[1] - p[0], p[2] - p[0])
                if p[:, 0].mean() < 0 and n[0] < 0:  # the driver's side, facing out
                    tris.append(p[:, [2, 1]])
    if not tris:
        raise ValueError("no white on the driver's side")
    c = police.CELL
    allp = np.concatenate(tris)
    i0, i1 = int(np.floor(allp[:, 0].min() / c)) - 2, int(np.ceil(allp[:, 0].max() / c)) + 2
    j0, j1 = int(np.floor(allp[:, 1].min() / c)) - 2, int(np.ceil(allp[:, 1].max() / c)) + 2
    image = Image.new("L", (i1 - i0 + 1, j1 - j0 + 1), 0)
    draw = ImageDraw.Draw(image)
    for t in tris:
        draw.polygon([(z / c - i0, (j1 + 1) - y / c) for z, y in t], fill=1)
    return np.asarray(image, bool), i0, j1


def vectorise(name: str, tol: float = 0.0015, min_area: float = 4e-6) -> dict:
    """{"fill": [{"poly": ...}], "clear": [{"poly": ...}]}: the white's outlines and holes."""
    mask, i0, j1 = white_mask(name)
    c = police.CELL
    loops = cutout._loops(mask.tolist())
    fill, clear = [], []
    outer = (
        1 if loops and cutout._area(max(loops, key=lambda l: abs(cutout._area(l)))) > 0 else -1
    )  # (the biggest loop is the white's own edge: its sign is the filled one)
    for loop in loops:
        area = cutout._area(loop) * outer
        pts = [((i0 + x) * c, (j1 + 1 - y) * c) for x, y in loop]
        poly = cutout._drop_collinear(cutout._simplify(pts, tol))
        if len(poly) < 3 or abs(area) * c * c < min_area:
            continue
        shape = {"poly": [[round(z, 4), round(y, 4)] for z, y in poly]}
        (fill if area > 0 else clear).append(shape)
    return {"fill": fill, "clear": clear}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("name")
    ap.add_argument("--tol", type=float, default=0.0015, help="m: how far the outline may be simplified")
    ap.add_argument("--save", type=Path, help="write the entry here (JSON)")
    a = ap.parse_args(argv)
    entry = vectorise(a.name, a.tol)
    print(
        a.name,
        {k: len(v) for k, v in entry.items()},
        "polygon points",
        sum(len(s["poly"]) for v in entry.values() for s in v),
    )
    if a.save:
        a.save.write_text(json.dumps(entry), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
