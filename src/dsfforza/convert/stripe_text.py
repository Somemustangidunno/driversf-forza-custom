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
from PIL import Image, ImageDraw, ImageFont

ATLAS = 2048  # the coordinates below are in this atlas's texels
SLOPE = 0.0336  # |dy/dx| of the stripes' centre lines
X0, X1 = 806, 1534  # the stripes' ends in u (front, rear)
HI = 8  # supersampling

AUTO: dict[str, str] = {}  # media -> variant applied by AtlasCache (none: only the stock car's finer atlas, FINE_MASK)
FINE_MASK = {"for_shelbygt500_10"}  # media whose stripe mask is read from the 2048 atlas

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
        tile = Image.open(ASSETS / f"{name}.png").convert("L").resize((int(width * HI), int(height * HI)), Image.LANCZOS)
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

    def nfs_mark(self, x: float, height: float, dy: float = 0.0):
        """The Need for Speed mark (assets/stripe_text/nfs.png: its alpha), `height` texels high, its left edge at canvas x, `dy` below the
        centre line."""
        tile = Image.open(ASSETS / "nfs.png").convert("L")
        width = height * tile.width / tile.height
        tile = tile.resize((int(width * HI), int(height * HI)), Image.LANCZOS)
        self._cut(tile, x + width / 2, dy)

    def result(self) -> np.ndarray:
        img = self.img.transpose(Image.ROTATE_180) if self.s.flip else self.img
        return np.asarray(img.resize((img.width // HI, img.height // HI), Image.BOX), np.uint8)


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
    c.band(-13, 13, a, b, 255)  # the band (26 texels: the photo's band is 47 px high, its pinstripes 7 and the gaps 5)
    c.band(-20, -16, a, b, 255)  # pinstripes
    c.band(16, 20, a, b, 255)
    scale = 26 / 47  # photo pixels -> texels
    gt, snake, gap, margin = 180 * scale, 124 * scale, 5 * scale, 14 * scale  # (the photograph's lettering starts close to the stripe's end)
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
        c.nfs_mark(rear - 84 if towards_rear > 0 else rear + 40, 32, 2.5)


def apply(alpha: np.ndarray, variant: str) -> np.ndarray:
    """`alpha` (2048 x 2048 uint8) with both side stripes' lettering redrawn."""
    out = alpha.copy()
    for strip in STRIPS:
        c = Canvas(strip, alpha)
        _lay_out(c, variant)
        x0, y0, x1, y1 = strip.box
        out[y0:y1, x0:x1] = c.result()
    return out


def fine_mask(media: str, family: str) -> bool:
    """Whether the car's stripe mask is read from its 2048 `nodamage_lod0` atlas (the lettering is drawn in that one's texels)."""
    return family == "nodamage" and media.lower() in FINE_MASK


def patched(media: str, family: str, width: int, height: int, rgba: bytes, variant: str | None = None):
    """`rgba` with the variant's lettering (default: AUTO's for `media`) in the nodamage atlas's alpha; unchanged for others."""
    variant = variant or AUTO.get(media.lower())
    if variant is None or family != "nodamage":
        return rgba
    px = np.frombuffer(bytes(rgba), np.uint8).reshape(height, width, 4).copy()
    a = px[..., 3]
    if (width, height) != (ATLAS, ATLAS):
        a = np.asarray(Image.fromarray(a).resize((ATLAS, ATLAS), Image.NEAREST))
    a = apply(a, variant)
    if (width, height) != (ATLAS, ATLAS):
        a = np.asarray(Image.fromarray(a).resize((width, height), Image.BOX))
    px[..., 3] = a
    return bytearray(px.tobytes())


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


def _texels(uv: np.ndarray, pos: np.ndarray):
    """Atlas texels (ix, iy) inside the triangle with the body point under each."""
    lo = np.maximum(np.floor(uv.min(0)).astype(int), 0)
    hi = np.minimum(np.ceil(uv.max(0)).astype(int), ATLAS - 1)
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
BAND, PIN_GAP, PIN = 0.285, 0.025, 0.025
HOOD_BOX_END = -2.10  # m (z): where the hood stripe's band ends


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
            value = np.where((ax < BAND) | ((ax > BAND + PIN_GAP) & (ax < BAND + PIN_GAP + PIN)), 255, 0).astype(np.uint8)
            if n.startswith("hood"):
                # the band ends short of the hood's front edge and the pinstripes close round its end in a box (photographs); the nose is
                # at -z
                z = p[:, 2]
                across = (z < HOOD_BOX_END - PIN_GAP) & (z > HOOD_BOX_END - PIN_GAP - PIN) & (ax < BAND + PIN_GAP + PIN)
                value = np.where(z < HOOD_BOX_END - PIN_GAP - PIN, 0, value)
                value = np.where(z < HOOD_BOX_END - PIN_GAP, 0, value)
                value = np.where(across, 255, value).astype(np.uint8)
        alpha[iy[zone], ix[zone]] = value[zone]


def _decal(alpha: np.ndarray, sections, want, anchor, right, tile: Image.Image, width: float, height: float, value: int) -> None:
    """Lay `tile` (coverage, 255 inked) on the body paint triangles `want(name, point)` selects: `anchor` is the centre of the
    decal, `right` the body direction its text reads along, `width` x `height` m; where it is inked the mask becomes `value`."""
    cov = np.asarray(tile, np.float32) / 255
    th, tw = cov.shape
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
        c = cov[(v[inside] * th).astype(int), (u[inside] * tw).astype(int)]
        keep = c >= 0.5
        alpha[iy[inside][keep], ix[inside][keep]] = value


def _shelby_nation() -> Image.Image:
    """The Shelby Nation decal (photographs: a double-line frame, the "S" mark at its left, SHELBY NATION in wide squared capitals), as coverage."""
    W, H = 1000, 170
    img = Image.new("L", (W, H), 0)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, W - 1, H - 1), outline=255, width=7)
    d.rectangle((16, 16, W - 17, H - 17), outline=255, width=4)
    # the mark: a rounded box with an S and a second line round it
    d.rounded_rectangle((30, 30, 190, 140), radius=34, outline=255, width=5)
    sfont = ImageFont.truetype("C:/Windows/Fonts/ariblk.ttf", 120)
    sb = sfont.getbbox("S")
    d.text((110 - (sb[0] + sb[2]) / 2, 85 - (sb[1] + sb[3]) / 2), "S", font=sfont, fill=255)
    # the lettering: DIN-like capitals stretched wide (the photographed font is a wide squared italic-less sans)
    font = ImageFont.truetype("C:/Windows/Fonts/bahnschrift.ttf", 200)
    try:
        font.set_variation_by_axes([700, 100])
    except Exception:  # noqa: BLE001 (a font without axes)
        pass
    text = "SHELBY NATION"
    bb = font.getbbox(text)
    tile = Image.new("L", (bb[2] - bb[0], bb[3] - bb[1]), 0)
    ImageDraw.Draw(tile).text((-bb[0], -bb[1]), text, font=font, fill=255)
    tile = tile.crop(tile.getbbox()).resize((730, 96), Image.LANCZOS)
    img.paste(tile, (225, 37), tile)
    return img


def jack_3d(alpha: np.ndarray, sections) -> np.ndarray:
    """`alpha` with Jack Rourke's centre stripes and decals laid on the body (variant "jack")."""
    out = alpha.copy()
    _centre_stripes(out, sections)
    nfs = Image.open(ASSETS / "nfs.png").convert("L")
    rear = lambda n, p: n.lower().startswith(("trunk", "bumperr")) & (p[:, 2] > 2.2) & (np.abs(p[:, 0]) < 0.32)  # noqa: E731
    # the Need for Speed mark right of the band, just under the right tail lamp, as the viewer behind the car sees it (photographs)
    _decal(out, sections, lambda n, p: n.lower().startswith(("bumperr", "trunk")) & (p[:, 2] > 2.1) & (p[:, 0] > 0.36) & (p[:, 0] < 0.62) & (p[:, 1] > 0.45),
           (0.47, 0.535, 2.3), (1, 0, 0), nfs, 0.07, 0.042, 255)
    # the Shelby Nation decal in the band on the rear bumper, a little below the boot lid
    _decal(out, sections, rear, (0.0, 0.585, 2.35), (1, 0, 0), _shelby_nation(), 0.50, 0.50 * 170 / 1000, 0)
    return out
