"""Side-stripe lettering of the Shelby GT500 (2010), redrawn from a font.

The converter read the car's stripe mask (the `nodamage` atlas alpha, stripes.py) from the 1024 atlas, where the "GT500" of
the side stripe is about 8 texels high: blobs. The car also has a 2048 atlas (`nodamage_lod0.xds`), where the side is a plane
mapped 1:1 (2.64 mm per texel both ways) and the lettering is 15 texels high; `fine_mask` has AtlasCache read that one, and
the lettering is redrawn exactly where it was, from a real font, at 8x and cut into the mask as antialiased holes.

The mask has one strip per side of the car. Both run front (small u) to rear along the body's rocker line, rising towards the
rear, but B's v is upside down (dv -> +y, A's -> -y), so a viewer outside the car reads each as the mask turned 180 degrees:
`Strip.flip`. The design is drawn in the viewer's frame and turned into the mask's.

The stock car keeps its own lettering: only the finer atlas is read (`fine_mask`). The Super Snake variant (`apply`) replaces the
two stock bands with the design of the real car's side stripe, copied from photographs of it (Jack Rourke's white Super Snake,
research/custom-cars.md): a dark band between two pinstripes, "GT 500" and "Super Snake" cut into it (the lettering is
assets/stripe_text/*.png, cut from the photo by tools/extract_snake_text.py). Variant "jack" (Jack Rourke's car) adds, at the rear
end, the Need for Speed mark (nfs.png); "supersnake" (the Super Snake) has none.
The car's other side reads the other way round: "Super Snake GT 500", the GT 500 nearest the nose.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

ATLAS = 2048  # the coordinates below are in this atlas's texels
SLOPE = 0.0336  # |dy/dx| of the stripes' centre lines
X0, X1 = 806, 1534  # the stripes' ends in u (front, rear)
HI = 8  # supersampling

# (which car wears which design, and whether its stripe mask is read from the 2048 atlas: convert/designs.py; "twin": the 2013 GT500 (FH1) has no stripe
# in its atlas, as the game paints them from its colour data: the twin stripes are laid on by position)

ASSETS = Path(__file__).resolve().parents[3] / "assets" / "stripe_text"


@dataclass(frozen=True)
class Strip:
    box: tuple  # the strip's region of the mask (x0, y0, x1, y1)
    y830: float  # centre line height at x = 830
    slope: float  # dy/dx of the centre line in the mask
    flip: bool  # the viewer outside the car sees the mask turned 180 degrees

    def cy(self, x: float) -> float:
        return self.y830 + self.slope * (x - 830)


STRIPS = (
    Strip((790, 1920, 1560, 2000), 1974.5, -SLOPE, False),
    Strip((790, 535, 1560, 635), 567.5, SLOPE, True),
)


class Canvas:
    """The strip's region at 8x in the viewer's frame; `x`/`cy` map mask texels to canvas texels."""

    def __init__(self, strip: Strip, alpha: np.ndarray):
        self.s = strip
        x0, y0, x1, y1 = strip.box
        crop = Image.fromarray(alpha[y0:y1, x0:x1])
        self.img = crop.resize((crop.width * HI, crop.height * HI), Image.NEAREST)
        if strip.flip:
            self.img = self.img.transpose(Image.ROTATE_180)
        self.draw = ImageDraw.Draw(self.img)
        self.points: list[tuple[int, int]] = []  # texels cut after the canvas is averaged down (the NFS mark's lines)

    def fx(self, x: float) -> float:
        """Canvas x (texels, region origin) of mask texel x."""
        x0, _, x1, _ = self.s.box
        return (x1 - x) if self.s.flip else (x - x0)

    def cy(self, x_canvas: float) -> float:
        """Centre line height (canvas texels) at canvas x."""
        x0, y0, x1, y1 = self.s.box
        x = x1 - x_canvas if self.s.flip else x_canvas + x0
        y = self.s.cy(x)
        return (y1 - y) if self.s.flip else (y - y0)

    def band(self, lo: float, hi: float, a: float, b: float, fill: int):
        """The strip between centre line offsets lo..hi (texels, down positive) and canvas x a..b."""
        pts = [(a, self.cy(a) + lo), (b, self.cy(b) + lo), (b, self.cy(b) + hi), (a, self.cy(a) + hi)]
        self.draw.polygon([(x * HI, y * HI) for x, y in pts], fill=fill)

    def lettering(self, name: str, x: float, width: float, height: float, dy: float = 0.0):
        """Cut the lettering assets/stripe_text/`name`.png in: `width` x `height` texels, left edge at canvas x, `dy` below the
        centre line, tilted with the stripe."""
        tile = (
            Image.open(ASSETS / f"{name}.png").convert("L").resize((int(width * HI), int(height * HI)), Image.LANCZOS)
        )
        self._cut(tile, x + width / 2, dy)

    def _cut(self, tile: Image.Image, cx: float, dy: float):
        """Cut the coverage image `tile` (255: hole) in, centred at canvas x `cx`, `dy` off the centre line, tilted with the stripe."""
        # the viewer sees the stripe rise towards the rear: to the right in the mask's own frame (the nose at the left), to the left in a
        # flipped one (the nose at the right)
        rising_right = not self.s.flip
        angle = math.degrees(math.atan(SLOPE)) * (1 if rising_right else -1)
        tile = tile.rotate(angle, expand=True, resample=Image.BICUBIC)
        px = int(cx * HI - tile.width / 2)
        py = int((self.cy(cx) + dy) * HI - tile.height / 2)
        hole = Image.new("L", self.img.size, 0)
        hole.paste(tile, (px, py))
        arr = np.asarray(self.img, np.int32) * (255 - np.asarray(hole, np.int32)) // 255
        self.img.paste(Image.fromarray(arr.astype(np.uint8)))
        self.draw = ImageDraw.Draw(self.img)

    def nfs_mark(self, x: float, height: float, dy: float = 0.0, outline: bool = False):
        """The Need for Speed mark (assets/stripe_text/nfs.png: its alpha), `height` texels high, its left edge at canvas x, `dy` below the
        centre line. `outline`: the side stripe's version, lines a texel wide (see `_nfs_lines`)."""
        tile = Image.open(ASSETS / "nfs.png").convert("L")
        width = height * tile.width / tile.height
        if outline:
            self._nfs_lines(x, width, height, dy)
            return
        tile = tile.resize((int(width * HI), int(height * HI)), Image.LANCZOS)
        self._cut(tile, x + width / 2, dy)

    def _nfs_lines(self, x: float, width: float, height: float, dy: float) -> None:
        """On the side stripe the mark is the band's own colour with its edges, the gap between its two shapes and the pocket of the left one
        in the light colour (a close photograph of the car). The lines are a texel wide, so they are made at the texels themselves, from the
        artwork's boundary (connected by construction), and cut at the end: drawn at 8x and averaged they came out in pieces and without their
        long points, which taper below a texel."""
        art = Image.open(ASSETS / "nfs.png").convert("L")
        W, H = max(8, round(width)), max(8, round(height))
        S = 4
        solid = np.asarray(art.resize((W * S, H * S), Image.LANCZOS)) > 127
        pad = 2 * S + 1
        closed = (
            np.asarray(
                Image.fromarray((solid * 255).astype(np.uint8))
                .filter(ImageFilter.MaxFilter(pad))
                .filter(ImageFilter.MinFilter(pad))
            )
            > 127
        )
        inner = closed.copy()
        inner[1:-1, 1:-1] = (
            closed[1:-1, 1:-1] & closed[:-2, 1:-1] & closed[2:, 1:-1] & closed[1:-1, :-2] & closed[1:-1, 2:]
        )
        pix = (closed & ~inner) | (closed & ~solid)
        low = pix.reshape(H, S, W, S).any(axis=(1, 3))
        # the two long points taper to nothing: their lines are drawn whole (the artwork's 1000 px coordinates; nfs.png is its box 5,228 halved)
        lines = Image.new("L", (W, H), 0)
        draw = ImageDraw.Draw(lines)
        sx, sy = W / art.width, H / art.height
        for (x0, y0), (x1, y1) in (((800, 410), (972, 240)), ((8, 815), (285, 640))):
            draw.line(
                [((x0 - 5) / 2 * sx, (y0 - 228) / 2 * sy), ((x1 - 5) / 2 * sx, (y1 - 228) / 2 * sy)], fill=255, width=1
            )
        low |= np.asarray(lines) > 0
        # onto the canvas: the stripe's slope is a shear (a column moves as one, so a line stays connected)
        rising_right = not self.s.flip
        slope = SLOPE if rising_right else -SLOPE
        cx = x + width / 2
        cy = self.cy(cx) + dy
        for j, i in zip(*np.nonzero(low)):
            ox = (i + 0.5) * width / W - width / 2
            oy = (j + 0.5) * height / H - height / 2
            self.points.append((int(np.floor(cx + ox)), int(np.floor(cy + oy - ox * slope))))

    def result(self, scale: int = 1) -> np.ndarray:
        """The strip's mask, `scale` times as fine as the atlas (the canvas is HI times as fine: averaged down by HI / scale)."""
        img = self.img.transpose(Image.ROTATE_180) if self.s.flip else self.img
        step = HI // scale
        low = np.asarray(img.resize((img.width // step, img.height // step), Image.BOX), np.uint8).copy()
        h, w = low.shape
        for px, py in self.points:  # (canvas texels; the canvas is turned 180 degrees into the mask on the other side)
            if self.s.flip:
                px, py = w // scale - 1 - px, h // scale - 1 - py
            if 0 <= px < w // scale and 0 <= py < h // scale:
                low[py * scale : (py + 1) * scale, px * scale : (px + 1) * scale] = 0
        return low


def _lay_out(c: Canvas, variant: str) -> None:
    """Draw the design in the viewer's frame: the front end of the strip is at the left (A) or the right (B), and the lettering
    reads left to right."""
    if variant not in ("supersnake", "jack"):
        raise ValueError(variant)
    front, rear = c.fx(X0), c.fx(X1)
    towards_rear = 1 if rear > front else -1  # the canvas direction of the rear
    a, b = sorted((c.fx(796), c.fx(1545)))
    c.band(-24, 24, a, b, 0)  # both stock bands go
    a, b = sorted((front, rear))
    c.band(
        -9, 9, a, b, 255
    )  # the band (18 texels = 4.7 cm: the whole stripe is 7.4 cm tall in the photographs, it was 10.6; the photo's band is 47 px)
    c.band(-14, -11, a, b, 255)  # pinstripes
    c.band(11, 14, a, b, 255)
    scale = 18 / 47  # photo pixels -> texels
    gt, snake, gap, margin = (
        180 * scale,
        124 * scale,
        5 * scale,
        14 * scale,
    )  # (the photograph's lettering starts close to the stripe's end)
    block = gt + gap + snake
    # the photo's side: GT 500 first, then Super Snake, from the nose; the other side has them the other way round
    if towards_rear > 0:
        left = front + margin
        c.lettering("gt500", left, gt, 33 * scale)
        c.lettering("supersnake", left + gt + gap, snake, 34 * scale)
    else:
        left = front - margin - block
        c.lettering("supersnake", left, snake, 34 * scale)
        c.lettering("gt500", left + snake + gap, gt, 33 * scale)
    if variant == "jack":
        # Jack Rourke's car carries the Need for Speed mark near the rear end (photographs of it): a little taller than the band, its bars
        # reaching past the band's lower edge, so they cut the lower pinstripe, and not up to the upper one
        c.nfs_mark(
            rear - 57.5 if towards_rear > 0 else rear + 32.5, 19, 1.5
        )  # (the solid mark; outline=True draws the outline version of the close photograph, kept)


HIRES = 2  # the finer mask of a variant's stripes (hires_mask): this many times the atlas's texels, for the lettering's thin strokes


def apply(alpha: np.ndarray, variant: str, fine: dict | None = None) -> np.ndarray:
    """`alpha` (2048 x 2048 uint8) with both side stripes' lettering redrawn; `fine` (a dict) receives each strip's box -> its mask HIRES times as fine."""
    out = alpha.copy()
    for strip in STRIPS:
        c = Canvas(strip, alpha)
        _lay_out(c, variant)
        x0, y0, x1, y1 = strip.box
        out[y0:y1, x0:x1] = c.result()
        if fine is not None:
            fine[strip.box] = c.result(HIRES)
    return out


def fine_mask(design, family: str) -> bool:
    """Whether the design's stripe mask is read from the car's 2048 `nodamage_lod0` atlas (the lettering is drawn in that one's texels)."""
    return family == "nodamage" and design.fine_mask


def patched(ctx, family: str, width: int, height: int, rgba: bytes, folder: Path | None = None):
    """`rgba` with the context's stripe design (designs.Design.stripe) in the nodamage atlas's alpha; unchanged for designs without one."""
    variant = ctx.design.stripe
    if variant is None or family != "nodamage":
        return rgba
    px = np.frombuffer(bytes(rgba), np.uint8).reshape(height, width, 4).copy()
    a = px[..., 3]
    if variant in LETTERED:
        return _lettered(ctx, family, px, LETTERED[variant], folder)
    if (width, height) != (ATLAS, ATLAS):
        a = np.asarray(Image.fromarray(a).resize((ATLAS, ATLAS), Image.NEAREST))
    fine: dict = {}
    if variant == "copy2010":
        if ctx.body is None:
            return rgba
        # drawn HIRES times finer than the atlas, so that the lettering keeps its strokes (hires_mask takes the whole of it)
        big = np.asarray(Image.fromarray(a).resize((ATLAS * HIRES, ATLAS * HIRES), Image.NEAREST))
        big = copy_2010_3d(big, ctx.body, HIRES)
        a = np.asarray(Image.fromarray(big).resize((ATLAS, ATLAS), Image.BOX))
        ctx.fine[family] = (a, {(0, 0, ATLAS, ATLAS): big})
        if (width, height) != (ATLAS, ATLAS):
            a = np.asarray(Image.fromarray(a).resize((width, height), Image.BOX))
        px[..., 3] = a
        return bytearray(px.tobytes())
    a = apply(a, variant, fine)
    if (
        variant == "jack" and ctx.body is not None
    ):  # the centre stripes and decals, laid on the paint triangles' own texels
        a = jack_3d(a, ctx.body)
    ctx.fine[family] = (a, fine)
    if (width, height) != (ATLAS, ATLAS):
        a = np.asarray(Image.fromarray(a).resize((width, height), Image.BOX))
    px[..., 3] = a
    return bytearray(px.tobytes())


@dataclass(frozen=True)
class Lettering:
    """A car's side lettering redrawn from its finer atlas. `text` are the lettering's places in the 1024 atlas (x0, y0, x1, y1 in its texels, and whether
    the mask reads it turned half a round there: the car's other side); `src` the same lettering, turned a quarter round, in the 2048 `nodamage_lod0`
    atlas (rows y0..y1, columns x0..x1 in its pixels), where it has a good three times the pixels. It is cut out, turned clockwise and set into each of
    `text` and a texel around it at HIRES times the 2048 atlas's texels. `fine`: the car's 2048 atlas has the layout of the 1024 one at twice the size
    (its stripe mask is read from it, designs.Design.fine_mask) and has the lettering's places blank; else the 2048 layout is another, and the 1024
    mask is kept, smoothly enlarged."""

    text: tuple
    src: tuple
    fine: bool = False


LETTERED = {
    # "FORD GTX1": a plate on the Ford GTX1's rocker, one place in the atlas (FH1 files)
    "gtx1": Lettering((((0, 118, 205, 138), False),), (1070, 978, 1133, 1623)),
    # "FORD GT" in the Ford GT's side stripes: one place per side (FH1 files)
    "ford_gt": Lettering(
        (((326, 366, 418, 378), True), ((326, 954, 418, 966), False)), (1965, 1398, 2037, 2041), fine=True
    ),
}


def _lettered(ctx, family: str, px: np.ndarray, spec: Lettering, folder: Path | None):
    """`px` with the lettering redrawn from the 2048 atlas (Lettering); the finer lettering goes to ctx.fine for hires_mask. Unchanged when the 2048
    atlas is not there or the atlas `px` is not the one the spec reads (a `fine` car's 1024 one)."""
    from dsfforza.convert import forza_materials as fm

    height, width = px.shape[:2]
    if folder is None or width != height or ATLAS % width or (spec.fine and width != ATLAS):
        return bytearray(px.tobytes())
    try:
        w2, h2, rgba2 = fm._decoded(fm.texture_path(folder, family, True))
    except FileNotFoundError:
        return bytearray(px.tobytes())
    if (w2, h2) != (ATLAS, ATLAS):
        return bytearray(px.tobytes())
    src_alpha = np.frombuffer(bytes(rgba2), np.uint8).reshape(h2, w2, 4)[..., 3]
    a = np.asarray(Image.fromarray(px[..., 3]).resize((ATLAS, ATLAS), Image.BICUBIC)).copy()
    k = ATLAS // 1024  # 2048 texels per 1024 texel
    sx0, sy0, sx1, sy1 = spec.src
    fine: dict = {}
    for (tx0, ty0, tx1, ty1), flip in spec.text:
        m = max(1, round((sy1 - sy0) / (tx1 - tx0)))  # source pixels in a texel of the 1024 atlas: the margin of one
        left = 1 if tx0 > 0 else 0  # (the lettering may start at the atlas's edge: no margin there)
        box = ((tx0 - left) * k, (ty0 - 1) * k, (tx1 + 1) * k, (ty1 + 1) * k)  # in the 2048 atlas's texels
        # the source's rows are y (along the lettering, its start at the bottom) and columns x (across it)
        crop = src_alpha[sy0 - m : sy1 + left * m, sx0 - m : sx1 + m]
        crop = np.rot90(
            crop, k=1 if flip else -1
        )  # clockwise: reads left to right (turned half a round on the other side)
        size = ((box[2] - box[0]) * HIRES, (box[3] - box[1]) * HIRES)
        big = np.asarray(Image.fromarray(np.ascontiguousarray(crop)).resize(size, Image.BICUBIC))
        a[box[1] : box[3], box[0] : box[2]] = np.asarray(
            Image.fromarray(big).resize((box[2] - box[0], box[3] - box[1]), Image.BOX)
        )
        fine[box] = big
    ctx.fine[family] = (a, fine)
    if width != ATLAS:
        a = np.asarray(Image.fromarray(a).resize((width, height), Image.BOX))
    px[..., 3] = a
    return bytearray(px.tobytes())


def hires_mask(ctx, family: str, width: int, height: int, rgba) -> tuple[int, int, bytearray] | None:
    """The stripe mask a variant's side lettering is cut from (stripes.py, cutout.py), HIRES times as fine as the atlas: the atlas's texels (2.6 mm) are
    about as wide as the strokes of the small "Super Snake" lettering. None where the car has none (the atlas as it is is then the mask)."""
    got = ctx.fine.get(family)
    if (
        got is None or width != height or (ATLAS * HIRES) % width
    ):  # (an atlas of 1024 or 2048: its texels repeat to the finer size)
        return None
    a, fine = got
    big = np.asarray(Image.fromarray(a).resize((ATLAS * HIRES, ATLAS * HIRES), Image.BICUBIC), np.uint8).copy()
    for (x0, y0, x1, y1), m in fine.items():
        big[y0 * HIRES : y1 * HIRES, x0 * HIRES : x1 * HIRES] = m
    px = np.frombuffer(bytes(rgba), np.uint8).reshape(height, width, 4)
    rep = ATLAS * HIRES // width
    out = np.repeat(np.repeat(px, rep, axis=0), rep, axis=1).copy()
    out[..., 3] = big
    return ATLAS * HIRES, ATLAS * HIRES, bytearray(out.tobytes())


# --- the rest of Jack Rourke's car (photographs): stripes and decals laid on the body in 3D ------------------------------------------


def _paint_triangles(sections, lod: int = 1):
    """(section name, uv texels (3, 2), positions (3, 3)) of every body-paint triangle drawn from the `nodamage` atlas."""
    from dsfforza.convert import forza_materials as fm

    for s in sections:
        for sub in s.subsections:
            if sub.lod != lod:
                continue
            m = fm.resolve(s, sub)
            if str(m.role) != "paint" or m.family != fm.NODAMAGE:
                continue
            pool = s.vertices_for(sub)
            for t in sub.triangles():
                yield (
                    s.name,
                    np.array([m.uv(pool[i].uv0) for i in t], float) * ATLAS,
                    np.array([pool[i].position for i in t], float),
                )


def _texels(uv: np.ndarray, pos: np.ndarray, size: int = ATLAS):
    """Atlas texels (ix, iy) inside the triangle with the body point under each (`uv` in texels of a `size` atlas)."""
    lo = np.maximum(np.floor(uv.min(0)).astype(int), 0)
    hi = np.minimum(np.ceil(uv.max(0)).astype(int), size - 1)
    if hi[0] < lo[0] or hi[1] < lo[1]:
        return None
    gx, gy = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1))
    v0, v1 = uv[1] - uv[0], uv[2] - uv[0]
    d = v0[0] * v1[1] - v0[1] * v1[0]
    if abs(d) < 1e-9:
        return None
    px, py = gx + 0.5 - uv[0][0], gy + 0.5 - uv[0][1]
    l1 = (px * v1[1] - py * v1[0]) / d
    l2 = (v0[0] * py - v0[1] * px) / d
    l0 = 1 - l1 - l2
    inside = (l0 >= 0) & (l1 >= 0) & (l2 >= 0)
    if not inside.any():
        return None
    p = l0[inside, None] * pos[0] + l1[inside, None] * pos[1] + l2[inside, None] * pos[2]
    return gx[inside], gy[inside], p


# the centre stripes: the stock twin stripes (|x| from 0.025 to 0.32 m, on the hood, roof, boot lid, wing and the bumpers' ends) become one
# band with a pinstripe on each side, as on Jack's car
BAND, PIN_GAP, PIN = (
    0.17,
    0.02,
    0.022,
)  # m: the band's half width, the gap, a pinstripe (narrower than the stock stripes; photographs)
# the hood: the band stops at the vent (z from -2.04 to -1.78) and starts again in front of it as a rectangle in a loop of pinstripe
HOOD_VENT = (-2.04, -1.78)
HOOD_RECT_END = -2.17


def _centre_stripes(alpha: np.ndarray, sections) -> None:
    for name, uv, pos in _paint_triangles(sections):
        n = name.lower()
        if not n.startswith(("hood", "trunk", "wing", "bumperr", "bumperf", "body")):
            continue
        hit = _texels(uv, pos)
        if hit is None:
            continue
        ix, iy, p = hit
        ax = np.abs(p[:, 0])
        zone = ax < 0.45
        if n.startswith("body"):
            zone &= p[:, 1] > 1.0  # the roof
        if n.startswith("bumperr"):
            zone &= p[:, 1] > 0.40
        if not zone.any():
            continue
        if n.startswith("bumperf"):  # the black front panel: no stripe on the nose
            value = np.zeros(len(ax), np.uint8)
        else:
            value = np.where((ax < BAND) | ((ax > BAND + PIN_GAP) & (ax < BAND + PIN_GAP + PIN)), 255, 0).astype(
                np.uint8
            )
            if n.startswith("hood"):
                z = p[:, 2]
                _inner, _side = ax < BAND, (ax > BAND + PIN_GAP) & (ax < BAND + PIN_GAP + PIN)
                # the band runs unbroken over the vent (its dark plate lies on top) to the nose, and ends in a pinstripe cap
                cap = (ax < BAND + PIN_GAP + PIN) & (z <= HOOD_RECT_END) & (z > HOOD_RECT_END - PIN_GAP - PIN)
                value = np.where(z > HOOD_RECT_END, value, np.where(cap, 255, 0)).astype(np.uint8)
        alpha[iy[zone], ix[zone]] = value[zone]


# The 2010 GT500's stripe design as five views of its body (tools/make_gt500_views.py): a pixel is 0 (no texel there), 1 (paint) or 2 (stripe) at
# VIEW_RES metres, the outermost body texel of the 2010 that faces the view. copy_2010_3d lays it on another car by position.
VIEW_RES = 0.0027
VIEW_EXTENT = {"x": (-1.1, 1.1), "y": (-0.1, 1.35), "z": (-2.7, 2.5)}  # Forza metres
VIEW_AXES = {
    "side_p": ("y", "z"),
    "side_n": ("y", "z"),
    "top": ("z", "x"),
    "front": ("y", "x"),
    "rear": ("y", "x"),
}  # (rows, columns)
VIEWS_FILE = ASSETS / "gt500_10_views.npz"


def view_shape(key: str) -> tuple[int, int]:
    return tuple(int((VIEW_EXTENT[a][1] - VIEW_EXTENT[a][0]) / VIEW_RES) + 1 for a in VIEW_AXES[key])


def view_of(normal: np.ndarray) -> str | None:
    """The view a surface facing `normal` (unit) is on: the side it faces, the roof, the nose, the tail (none: it faces none of them squarely)."""
    nx, ny, nz = normal
    if nx > 0.5:
        return "side_p"
    if nx < -0.5:
        return "side_n"
    if ny > 0.5:
        return "top"
    if nz < -0.5:
        return "front"
    if nz > 0.5:
        return "rear"
    return None


def view_pixels(key: str, p: np.ndarray):
    """(rows, columns, depth, inside) of body points `p` (N, 3) on the view `key`; the greater depth is the outer surface."""
    axis = {"x": 0, "y": 1, "z": 2}
    ra, ca = VIEW_AXES[key]
    rows = np.floor((p[:, axis[ra]] - VIEW_EXTENT[ra][0]) / VIEW_RES).astype(int)
    cols = np.floor((p[:, axis[ca]] - VIEW_EXTENT[ca][0]) / VIEW_RES).astype(int)
    depth = {"side_p": p[:, 0], "side_n": -p[:, 0], "top": p[:, 1], "front": -p[:, 2], "rear": p[:, 2]}[key]
    h, w = view_shape(key)
    return rows, cols, depth, (rows >= 0) & (rows < h) & (cols >= 0) & (cols < w)


_VIEWS: dict = {}


def copy_2010_3d(alpha: np.ndarray, sections, scale: int = 1) -> np.ndarray:
    """`alpha` with the 2010 GT500's stripe design (racing stripes front to back, the side stripes with their GT500 lettering, the nose and tail
    pieces) on the body paint triangles' own texels: each texel takes the value of the 2010's body at the same place (the views above).
    `alpha` may be `scale` times finer than the atlas."""
    if not _VIEWS:
        with np.load(VIEWS_FILE) as f:
            _VIEWS.update({k: f[k] for k in f.files})
    out = alpha.copy()
    for name, uv, pos in _paint_triangles(sections):
        hit = _texels(uv * scale, pos, ATLAS * scale)
        if hit is None:
            continue
        normal = np.cross(pos[1] - pos[0], pos[2] - pos[0])
        norm = np.linalg.norm(normal)
        key = view_of(normal / norm) if norm > 1e-12 else None
        if key is None:
            continue
        ix, iy, p = hit
        rows, cols, _, inside = view_pixels(key, p)
        v = np.zeros(len(p), np.uint8)
        v[inside] = _VIEWS[key][rows[inside], cols[inside]]
        if name.lower().startswith(
            "bumperr"
        ):  # (the 2010's tail pieces: the top of the bumper only, its diffuser is another shape on the 2013)
            v[p[:, 1] < 0.40] = 0
        known = v > 0
        out[iy[known], ix[known]] = np.where(v[known] == 2, 255, 0).astype(np.uint8)
    return out


def _decal(
    alpha: np.ndarray, sections, want, anchor, right, tile: Image.Image, width: float, height: float, value: int
) -> None:
    """Lay `tile` (coverage, 255 inked) on the body paint triangles `want(name, point)` selects: `anchor` is the centre of the
    decal, `right` the body direction its text reads along, `width` x `height` m; where it is inked the mask becomes `value`."""
    base = np.asarray(tile, np.float32) / 255
    th, tw = base.shape
    blurred: dict[int, np.ndarray] = {}  # the artwork averaged over a texel's footprint, by footprint in artwork pixels
    anchor, right = np.asarray(anchor, float), np.asarray(right, float)
    for name, uv, pos in _paint_triangles(sections):
        if np.linalg.norm(pos.mean(0) - anchor) > max(width, height) + 0.5:
            continue
        hit = _texels(uv, pos)
        if hit is None:
            continue
        ix, iy, p = hit
        sel = want(name, p)
        if not sel.any():
            continue
        d = p - anchor
        u = d @ right / width + 0.5
        v = 0.5 - d[:, 1] / height
        inside = sel & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
        if not inside.any():
            continue
        # a texel is a few millimetres across: a thin tip of the artwork covers only part of one and a point sample would drop it, so each
        # texel takes the artwork averaged over its footprint and is inked from 30 % covered (the NFS mark's points were lost)
        area3 = 0.5 * np.linalg.norm(np.cross(pos[1] - pos[0], pos[2] - pos[0]))
        areauv = 0.5 * abs((uv[1] - uv[0])[0] * (uv[2] - uv[0])[1] - (uv[1] - uv[0])[1] * (uv[2] - uv[0])[0])
        mpt = math.sqrt(area3 / areauv) if areauv > 1e-9 and area3 > 0 else 0.003
        foot = int(np.clip(round(mpt * tw / width), 1, 40))
        if foot not in blurred:
            img = Image.fromarray((base * 255).astype(np.uint8)).filter(ImageFilter.BoxBlur(foot / 2))
            blurred[foot] = np.asarray(img, np.float32) / 255
        c = blurred[foot][(v[inside] * th).astype(int), (u[inside] * tw).astype(int)]
        keep = c >= 0.3
        alpha[iy[inside][keep], ix[inside][keep]] = value


def _nation_letters() -> Image.Image:
    """N A T I O N as the Shelby American logo builds its capitals (measured on SHELBY: 51 high, stems 16 wide, 0.25 oblique, extended)."""
    S = 4  # supersampling
    cap, stem, gap, shear = 51, 16, 6, 0.25
    widths = {"N": 70, "A": 76, "T": 66, "I": stem, "O": 70}
    total = sum(widths[c] for c in "NATION") + gap * 5
    img = Image.new("L", (total * S, cap * S), 0)
    d = ImageDraw.Draw(img)

    def poly(points, x0):
        d.polygon([((x0 + x) * S, y * S) for x, y in points], fill=255)

    def rect(x0, y0, x1, y1, x_off):
        d.rectangle(((x_off + x0) * S, y0 * S, (x_off + x1) * S - 1, y1 * S - 1), fill=255)

    x = 0
    for ch in "NATION":
        w = widths[ch]
        if ch == "N":
            rect(0, 0, stem, cap, x)
            rect(w - stem, 0, w, cap, x)
            poly([(0, 0), (stem + 4, 0), (w, cap), (w - stem - 4, cap)], x)
        elif ch == "A":
            poly([(0, cap), (24, 0), (24 + stem + 2, 0), (stem + 2 + 4, cap)], x)
            poly([(w, cap), (w - 24, 0), (w - 24 - stem - 2, 0), (w - stem - 2 - 4, cap)], x)
            rect(16, 32, w - 16, 44, x)
        elif ch == "T":
            rect(0, 0, w, 14, x)
            rect((w - stem) // 2, 0, (w + stem) // 2, cap, x)
        elif ch == "I":
            rect(0, 0, stem, cap, x)
        elif ch == "O":
            d.rounded_rectangle((x * S, 0, (x + w) * S - 1, cap * S - 1), radius=18 * S, fill=255)
            d.rounded_rectangle(
                ((x + stem) * S, 14 * S, (x + w - stem) * S - 1, (cap - 14) * S - 1), radius=8 * S, fill=0
            )
        x += w + gap
    img = img.resize((total, cap), Image.LANCZOS)
    return img.transform(
        (total + int(shear * cap), cap), Image.AFFINE, (1, shear, -shear * cap, 0, 1, 0), Image.BICUBIC
    )


_NATION = None


def _shelby_nation() -> Image.Image:
    """The Shelby Nation decal as coverage: the Shelby American logo (assets/stripe_text/shelby_logo_source.png: the "CS" mark with its flag,
    the double-line frame, SHELBY in oblique extended capitals, the rules under it) with the frame stretched to take NATION after SHELBY
    and the "AMERICAN, INC." line left out, as on Jack's car (photographs)."""
    global _NATION  # noqa: PLW0603
    if _NATION is not None:
        return _NATION
    src = np.asarray(Image.open(ASSETS / "shelby_logo_source.png").convert("L"), np.float32)
    cov = (255 - src).clip(0, 255)
    cov = cov[249:350, 26:574]  # the logo: 101 rows, 548 columns
    left, shelby, right = cov[:, :122], cov[:, 122:518].copy(), cov[:, 522:]
    # AMERICAN, INC. goes: the bottom band is the rules alone (a column from the rules left of it, repeated)
    rules = np.repeat(cov[76:, 190:191], shelby.shape[1], axis=1)
    shelby[76:, 233 - 122 : 480 - 122] = rules[:, 233 - 122 : 480 - 122]
    # NATION: drawn letter by letter in SHELBY's own build (measured on the logo: capitals 51 high, stems 16 wide, set 0.25 oblique)
    tile = _nation_letters()
    gap = 30
    extra = gap + tile.width + 20
    top = np.repeat(cov[:, 300:301], extra, axis=1)
    mid = np.zeros((cov.shape[0], extra), np.float32)
    mid[:27] = top[:27]
    mid[76:] = np.repeat(cov[76:, 190:191], extra, axis=1)
    mid[27:76] = 0
    body = np.concatenate([left, shelby, mid, right], axis=1)
    # the frame's straight runs: a row of the top or bottom band that is a line is a full line from the mark to the right end, any other
    # row is empty there (the seams of the pieces left notches and ticks)
    lo, hi = 150, body.shape[1] - 60
    for rows in (range(26), range(78, body.shape[0])):
        for r in rows:
            if (body[r, lo:hi] > 110).mean() > 0.55:
                body[r, 118 : body.shape[1] - 44] = 255
            else:
                body[r, lo:hi] = 0
    body[27:77, 518:546] = 0  # (the seam between SHELBY and NATION: nothing of the lettering is here)
    out = Image.fromarray(body.astype(np.uint8))
    x0 = left.shape[1] + shelby.shape[1] + gap
    out.paste(tile, (x0, 27), tile)
    _NATION = out.point(lambda v: 255 if v > 110 else 0)
    return _NATION


_AMERICAN = None


def _shelby_american() -> Image.Image:
    """The Shelby American, Inc. logo as it is (assets/stripe_text/shelby_logo_source.png), as coverage: what Jack's car carries on its rear
    bumper band. `_shelby_nation` is the SHELBY NATION variant of it, kept but not used."""
    global _AMERICAN  # noqa: PLW0603
    if _AMERICAN is None:
        src = np.asarray(Image.open(ASSETS / "shelby_logo_source.png").convert("L"), np.float32)
        cov = (255 - src).clip(0, 255)[249:350, 26:574]
        _AMERICAN = Image.fromarray(cov.astype(np.uint8)).point(lambda v: 255 if v > 110 else 0)
    return _AMERICAN


def jack_3d(alpha: np.ndarray, sections) -> np.ndarray:
    """`alpha` with Jack Rourke's centre stripes and decals laid on the body (variant "jack")."""
    out = alpha.copy()
    _centre_stripes(out, sections)
    nfs = Image.open(ASSETS / "nfs.png").convert("L")
    rear = lambda n, p: n.lower().startswith(("trunk", "bumperr")) & (p[:, 2] > 2.2) & (np.abs(p[:, 0]) < 0.32)  # noqa: E731
    # the Need for Speed mark right of the band, a little below the boot badge's centre (jackgt500 7.png, read along the car's own axes: the photo is rolled about 20 degrees), as the viewer behind the car sees it
    _decal(
        out,
        sections,
        lambda n, p: (
            n.lower().startswith(("bumperr", "trunk"))
            & (p[:, 2] > 2.1)
            & (p[:, 0] > 0.20)
            & (p[:, 0] < 0.45)
            & (p[:, 1] > 0.62)
        ),
        (0.26, 0.70, 2.25),
        (1, 0, 0),
        nfs,
        0.08,
        0.048,
        255,
    )
    # the Shelby American, Inc. decal in the band on the rear bumper, a little below the boot lid (photographs; 0.28 m, the logo's own proportions)
    _decal(
        out,
        sections,
        rear,
        (0.0, 0.605, 2.35),
        (1, 0, 0),
        _shelby_american(),
        0.28,
        0.28 * _shelby_american().height / _shelby_american().width,
        0,
    )
    return out
