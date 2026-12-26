"""A neutral racing stripe baked into a texture, for the body paint (instead of stripe geometry).

The paint shader (`GLOBAL_Chassis`, research/paint-re.md) reads a texel as red = grey albedo, green =
specular mask, blue = how much the palette colour tints it: a texel with blue 0 stays the grey it is,
whatever colour the player picks. The shared paint atlas has such texels (forza2dsf.materials.STRIPE_GREYS)
and the plain paint texel (PAINT_UV). A car that carries its own copy of the paint material
(`GLOBAL_Chassis`, `GLOBAL_Chassis_LOD1`) pointing at its own texture can lay the two out in Forza's own
UV layout: the stripe where Forza's `nodamage` mask is set, the paint texel elsewhere. The stripe then has
per-texel edges and no geometry: no hairlines at the seams, no pieces standing out.

`build(...)` makes that texture. Where a stripe meets the edge of a UV island it is carried a few texels
past it (`grow`, into texels no paint triangle covers), or bilinear filtering and the mip levels bring the
paint texel in along the seam.
"""

from __future__ import annotations

import numpy as np

from dsfforza.formats import dds as dds_fmt

SIZE = 1024  # the plate's side: Forza's nodamage atlas, texel for texel
GROW = 4  # texels a stripe is carried past the edge of the UV islands
SUPER = 4  # the outline is drawn this many times finer than the plate, then averaged down


def weight(alpha: np.ndarray) -> np.ndarray:
    """The stripe's share of each texel, from the mask's outline: the mask is cleaned (cutout.stripe_alpha: no specks or
    pinholes), its outline taken where the alpha crosses the half-way line between texels (the outline the stripe
    geometry was cut along, cutout.mask_triangles), filled at SUPER x the size and averaged down: sharp straight edges
    with one anti-aliased texel. The atlas's own alpha is DXT5: its blocks, used as they are, gave blocky, ragged edges."""
    from PIL import Image, ImageDraw

    from dsfforza.convert import cutout

    height, width = alpha.shape
    cleaned = cutout.stripe_alpha(alpha)
    mask = cleaned >= cutout.ALPHA_PASS
    padded = np.zeros((height + 2, width + 2), bool)
    padded[1:-1, 1:-1] = mask
    window = np.zeros(padded.shape, np.int16)
    window[1:-1, 1:-1] = cleaned
    tris, _ = cutout._fork_mask_triangles(padded.tolist(), -1.0, -1.0, cutout.FORK_CUT_TOLERANCE, window)
    big = Image.new("L", (width * SUPER, height * SUPER), 0)
    draw = ImageDraw.Draw(big)
    for tri in tris:
        draw.polygon([(x * SUPER, y * SUPER) for x, y in tri], fill=255)
    fine = np.asarray(big, np.float32).reshape(height, SUPER, width, SUPER)
    return fine.mean(axis=(1, 3)) / 255.0


def grown(w: np.ndarray, covered: np.ndarray | None, texels: int = GROW) -> np.ndarray:
    """`w` with every stripe texel's value carried `texels` steps into the texels nothing covers."""
    if covered is None or texels <= 0:
        return w
    free = ~covered
    out = w.copy()
    for _ in range(texels):
        step = out.copy()
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                step = np.maximum(step, np.roll(np.roll(out, dy, 0), dx, 1))
        out = np.where(free, np.maximum(out, step), out)
    return out


def texels(alpha: np.ndarray, covered: np.ndarray | None, paint: tuple[int, int, int], stripe: tuple[int, int, int]):
    """RGB texels of the plate: `paint` where the mask is clear, `stripe` where it is set, blended on its edge.
    alpha: the mask's alpha at the plate's size (AtlasCache.stripe_mask, as it is)."""
    w = grown(weight(alpha), covered)[..., None]
    rgb = np.asarray(paint, np.float32) * (1 - w) + np.asarray(stripe, np.float32) * w
    return np.clip(np.rint(rgb), 0, 255).astype(np.uint8)


def encode(rgba: bytes, width: int, height: int, mips: int) -> bytes:
    """DXT1 DDS with mip levels. Each block's end points are fitted by least squares (dds._colour_blocks_hq): the plain
    encoder gave the stripe's one-texel pinstripe ragged, dashed edges in the game."""
    levels, level = [], (rgba, width, height)
    for n in range(mips):
        data, w, h = level
        px = dds_fmt._blocks(data, w, h)
        levels.append(dds_fmt._colour_blocks_hq(px[:, :, :3], np.ones(px.shape[:2], bool)).tobytes())
        if n + 1 < mips:
            level = dds_fmt.downsample(*level)
            if level[1] < 4 or level[2] < 4:
                mips = n + 1
                break
    return dds_fmt.dds_header(width, height, mips, None, b"DXT1") + b"".join(levels[:mips])


def build(alpha: np.ndarray, covered: np.ndarray | None, paint, stripe, mips: int = 11) -> bytes:
    """The plate as a DXT1 DDS with mip levels (the shared paint atlas is DXT1)."""
    height, width = alpha.shape
    rgb = texels(alpha, covered, paint, stripe)
    rgba = np.dstack([rgb, np.full((height, width), 255, np.uint8)])
    return encode(rgba.tobytes(), width, height, mips)


def at(atlas: tuple[int, int, bytes], uv: tuple[float, float]) -> tuple[int, int, int]:
    """The RGB of the shared atlas (width, height, RGBA) at `uv` (texel centres, as the STRIPE_GREYS table gives them)."""
    width, height, rgba = atlas
    x, y = min(width - 1, int(uv[0] * width)), min(height - 1, int(uv[1] * height))
    i = (y * width + x) * 4
    return rgba[i], rgba[i + 1], rgba[i + 2]
