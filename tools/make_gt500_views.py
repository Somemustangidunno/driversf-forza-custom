"""The 2010 GT500's stripe design as four views of its body (assets/stripe_text/gt500_10_views.npz), for the 2013 GT500 (stripe_text.copy_2010_3d).

    uv run --with pillow --with numpy python tools/make_gt500_views.py [out/cache/fm4/FOR_ShelbyGT500_10]

The 2010 draws its racing stripes in the alpha of its 2048 `nodamage_lod0` atlas (opaque: stripe, the "GT500" lettering is a hole in it); the
Forza Horizon 1 2013 GT500 has none in its atlas but the same design. Each body paint texel of the 2010 is put on the view its triangle faces
(side +x, side -x, top, front, rear: the outermost wins) at stripe_text.VIEW_RES metres a pixel; a view pixel is 0 without a texel, 1 paint, 2 stripe.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np

from dsfforza import REPO
from dsfforza.convert import forza_materials as fm
from dsfforza.convert import stripe_text as st
from dsfforza.convert.forza2dsf.car import load_car

OUT = st.VIEWS_FILE


def build(folder: Path) -> dict[str, np.ndarray]:
    car = load_car(folder, folder.name.lower())
    width, height, rgba = fm._decoded(fm.texture_path(folder, fm.NODAMAGE, True))
    assert (width, height) == (st.ATLAS, st.ATLAS), (width, height)
    mask = np.frombuffer(bytes(rgba), np.uint8).reshape(height, width, 4)[..., 3]
    seen: dict[str, list] = {k: [] for k in st.VIEW_AXES}  # view -> [(rows, cols, depth, value)]
    for _, uv, pos in st._paint_triangles(car.body):
        hit = st._texels(uv, pos)
        if hit is None:
            continue
        ix, iy, p = hit
        normal = np.cross(pos[1] - pos[0], pos[2] - pos[0])
        norm = np.linalg.norm(normal)
        key = st.view_of(normal / norm) if norm > 1e-12 else None
        if key is None:
            continue
        rows, cols, depth, inside = st.view_pixels(key, p)
        value = np.where(mask[iy, ix] >= 128, 2, 1).astype(np.uint8)
        seen[key].append((rows[inside], cols[inside], depth[inside], value[inside]))
    views = {}
    for key, parts in seen.items():
        img = np.zeros(st.view_shape(key), np.uint8)
        if parts:
            rows, cols, depth, value = (np.concatenate(c) for c in zip(*parts, strict=True))
            order = np.argsort(depth, kind="stable")  # the outer texel is written last
            img[rows[order], cols[order]] = value[order]
        for _ in range(4):  # a hole between texels takes the commonest of its neighbours
            empty = img == 0
            if not empty.any():
                break
            pad = np.pad(img, 1)
            stack = np.stack(
                [
                    pad[1 + dy : 1 + dy + img.shape[0], 1 + dx : 1 + dx + img.shape[1]]
                    for dy in (-1, 0, 1)
                    for dx in (-1, 0, 1)
                ]
            )
            stripes, paint = (stack == 2).sum(0), (stack == 1).sum(0)
            fill = np.where(stripes > paint, 2, np.where(paint > 0, 1, 0)).astype(np.uint8)
            img[empty] = fill[empty]
        views[key] = img
    return views


if __name__ == "__main__":
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else REPO / "out" / "cache" / "fm4" / "FOR_ShelbyGT500_10"
    views = build(folder)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(OUT, **views)
    print(OUT, OUT.stat().st_size, {k: v.shape for k, v in views.items()})
