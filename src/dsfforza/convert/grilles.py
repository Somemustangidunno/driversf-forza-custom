"""Forza's mesh grilles drawn with their own pattern (research/fm3-ingame-2026-12-16.md, "Grilles as one flat colour").

Forza's grille shaders (grille1/grille2, and their _alpha versions) tile a shared pattern over the grille's UVs:
Media/cars/Shared.zip's grille1_s_LOD0.xds (a diamond mesh) and grille2_s_LOD0.xds (a honeycomb), 128 x 128 greyscale masks,
255 on the bars and 0 in the holes (textures.xml: Grille1/2DiffuseSampler). The UVs run over many repeats (a triangle spans a
median 3.3 of them, 90% under 9, some 100), which no atlas region holds, so the converter drew them in one flat colour.

Here a grille's triangles are cut at every BLOCK-th repeat (split_section, on the carbin sections before texturing), so each
piece lies in one block of BLOCK x BLOCK repeats; the atlas gets that block once per pattern (AtlasCache.get of
grille_family: bars BAR, holes HOLE, as DSF has no alpha test there) and the pieces take it as a tiling part laid triangle by
triangle (dsf_materials.TileWrapped, the UVs scaled by 1 / BLOCK). A triangle over more than MAX_CELLS blocks is left whole
(TileWrapped clamps what it can't hold). The pattern files come from the game's disc (port_car.extract_dash_media: <cache>/<game>/
dash_media/shared/grilles); without them grilles stay one flat colour as before.
"""

from __future__ import annotations

import dataclasses
import math
from pathlib import Path

PATTERNS = {"grille1": "grille1", "grille1_alpha": "grille1", "grille2": "grille2", "grille2_alpha": "grille2"}
BLOCK = 8  # pattern repeats per atlas block side
TILE = 32  # texels per repeat in the block (the block is 256 x 256)
MAX_CELLS = 16  # blocks a triangle is cut into at most
MAX_LOD = 2  # the pattern on Forza's two finest LODs (the driven car, close traffic); coarser ones keep the flat colour
SEP = "%"  # family name: nodamage%grille1 (forza_materials.base_family maps it back to nodamage; not "#": upstream's lights#raw)
BAR = (58, 58, 60)  # the bars: dark plastic; Forza lights them, DSF's chassis material draws the texel as it is
HOLE = (8, 8, 9)  # the holes: what's behind the grille


def pattern_of(technique: str) -> str | None:
    return PATTERNS.get(technique.lower())


def grille_family(base: str, pattern: str) -> str:
    return f"{base}{SEP}{pattern}"


def pattern_file(car_dir: Path, pattern: str) -> Path | None:
    """The game's pattern mask for a car folder (<cache>/<game>/<media>): <cache>/<game>/dash_media/shared/grilles."""
    folder = Path(car_dir).parent / "dash_media" / "shared" / "grilles"
    short = pattern[len("grille") :]  # extracted under the zip member's prefix: grille1_s_LOD0.xds -> 1_s_LOD0.xds
    from dsfforza.formats import xds

    names = (
        f"{pattern}_s_LOD0.xds",
        f"{short}_s_LOD0.xds",
        f"{pattern}.xds",
        f"{short}.xds",
        f"{pattern}_alpha.xds",
        f"{short}_alpha.xds",
    )
    found = [folder / n for n in names if (folder / n).is_file()]
    # a block format first (FM3's grille1.xds is DXT5 where its grille1_alpha.xds is 8_8_8_8; FM4's grille1.xds is a format
    # the decoder doesn't read), the 8_8_8_8 one as the last resort
    for path in found:
        if xds.parse_header(path.read_bytes()[: xds.HEADER_SIZE])[0] in xds.FORMATS:
            return path
    return next(
        (path for path in found if xds.parse_header(path.read_bytes()[: xds.HEADER_SIZE])[0] == FORMAT_8888), None
    )


FORMAT_8888 = 6  # Xenos k_8_8_8_8, uncompressed: FM3's loose grille1_alpha.xds / grille2_alpha.xds


def _mask_8888(data: bytes, w: int, h: int):
    """The pattern mask of a tiled 8_8_8_8 texture: its texels untiled (xds's tiling, one 4-byte texel per element) and the
    channel that varies most (the mask; the byte order of the channels doesn't matter for that)."""
    import numpy as np

    from dsfforza.formats import xds

    payload = data[xds.HEADER_SIZE :]
    aligned_w, aligned_h = (w + 31) & ~31, (h + 31) & ~31
    count = min(aligned_w * aligned_h, len(payload) // 4)
    n = np.arange(count, dtype=np.int64)
    x, y = xds.tiled_x(n, w, 4), xds.tiled_y(n, w, 4)
    inside = (x < w) & (y < h)
    texels = np.frombuffer(payload, np.uint8, count * 4).reshape(count, 4)[inside]
    img = np.zeros((h, w, 4), np.uint8)
    img[y[inside], x[inside]] = texels
    return img[..., int(np.argmax(img.reshape(-1, 4).std(0)))]


def block_image(path: Path) -> tuple[int, int, bytearray]:
    """BLOCK x BLOCK repeats of the pattern as RGBA: BAR where the mask is set, HOLE elsewhere (blended by the mask)."""
    import numpy as np
    from PIL import Image

    from dsfforza.formats import xds

    data = path.read_bytes()
    fmt, w, h = xds.parse_header(data)
    if fmt == FORMAT_8888:
        mask_u8 = _mask_8888(data, w, h)
    else:
        blocks, w, h, fourcc = xds.untile(data)
        mask_u8 = np.frombuffer(bytes(xds.decode_rgba(blocks, w, h, fourcc)), np.uint8).reshape(h, w, 4)[..., 3]
    mask = (
        np.asarray(Image.fromarray(np.ascontiguousarray(mask_u8)).resize((TILE, TILE), Image.BILINEAR), float) / 255.0
    )
    tile = np.empty((TILE, TILE, 4), np.uint8)
    for c in range(3):
        tile[..., c] = np.round(HOLE[c] + (BAR[c] - HOLE[c]) * mask)
    tile[..., 3] = 255
    block = np.tile(tile, (BLOCK, BLOCK, 1))
    return block.shape[1], block.shape[0], bytearray(block.tobytes())


def _clip(poly, axis: int, lo: float, hi: float):
    """Sutherland-Hodgman of a polygon [(t-uv (2,), weights {vertex: w})] to lo <= uv[axis] <= hi."""
    for bound, keep_above in ((lo, True), (hi, False)):
        out = []
        n = len(poly)
        for i in range(n):
            a, b = poly[i], poly[(i + 1) % n]
            ina = a[0][axis] >= bound if keep_above else a[0][axis] <= bound
            inb = b[0][axis] >= bound if keep_above else b[0][axis] <= bound
            if ina:
                out.append(a)
            if ina != inb:
                t = (bound - a[0][axis]) / (b[0][axis] - a[0][axis])
                uv = (a[0][0] + t * (b[0][0] - a[0][0]), a[0][1] + t * (b[0][1] - a[0][1]))
                w = {k: v * (1 - t) for k, v in a[1].items()}
                for k, v in b[1].items():
                    w[k] = w.get(k, 0.0) + v * t
                out.append((uv, w))
        poly = out
        if len(poly) < 3:
            return []
    return poly


def _blend(pool, weights):
    """A vertex from the pool's vertices by weight: position, normal (renormalised), both UVs; the extra bytes of the heaviest."""
    from dsfforza.formats import carbin

    def mix(attr, n):
        return tuple(sum(getattr(pool[k], attr)[i] * w for k, w in weights.items()) for i in range(n))

    nrm = mix("normal", 3)
    ln = math.sqrt(sum(c * c for c in nrm)) or 1.0
    heaviest = max(weights, key=weights.get)
    return carbin.Vertex(
        position=mix("position", 3),
        uv0=mix("uv0", 2),
        uv1=mix("uv1", 2),
        normal=tuple(c / ln for c in nrm),
        extra=pool[heaviest].extra,
    )


def split_section(section, block: int = BLOCK) -> int:
    """Cuts the section's grille subsections (LOD 1 and coarser) at every `block`-th repeat of their pattern; returns the pieces
    added. The new vertices go at the end of the section's pool; the subsection becomes a triangle list."""
    from dsfforza.formats import carbin

    pool = list(section.lod_vertices)
    added = 0
    subs = []
    for sub in section.subsections:
        if not 1 <= sub.lod <= MAX_LOD or pattern_of(sub.material) is None:
            subs.append(sub)
            continue
        xo, xs, yo, ys = sub.uv_transform[:4]

        def tuv(v, xs=xs, xo=xo, ys=ys, yo=yo):
            return ((v.uv0[0] * xs + xo) / block, (v.uv0[1] * ys + yo) / block)

        indices = []
        for tri in sub.triangles():
            corners = [(tuv(section.lod_vertices[i]), {i: 1.0}) for i in tri]
            us, vs = [c[0][0] for c in corners], [c[0][1] for c in corners]
            cells = [
                (i, j)
                for i in range(math.floor(min(us)), math.ceil(max(us)))
                for j in range(math.floor(min(vs)), math.ceil(max(vs)))
            ]
            if len(cells) <= 1 or len(cells) > MAX_CELLS:
                indices += list(tri)
                continue
            for i, j in cells:
                poly = _clip(_clip(corners, 0, i, i + 1), 1, j, j + 1)
                if len(poly) < 3:
                    continue
                ids = []
                for _, w in poly:
                    if len(w) == 1 and abs(next(iter(w.values())) - 1.0) < 1e-9:
                        ids.append(next(iter(w)))
                    else:
                        pool.append(_blend(section.lod_vertices, w))
                        ids.append(len(pool) - 1)
                for k in range(1, len(ids) - 1):
                    indices += [ids[0], ids[k], ids[k + 1]]
                    added += 1
        subs.append(dataclasses.replace(sub, index_type=4, indices=indices))
    if added:
        section.lod_vertices = carbin._VertexPool(pool)
        section.subsections = subs
    return added
