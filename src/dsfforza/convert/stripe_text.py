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
assets/stripe_text/*.png, cut from the photo by tools/extract_snake_text.py) and, at the rear end, the Need for Speed mark.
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

    def nfs_mark(self, x: float, band: float):
        """The Need for Speed mark (two leaning bars with a flag between them), `x` the left edge of its box, `band` the band's height."""
        h = band * 1.24  # the bars stand a little proud of the band
        lean = 0.61 * h
        w = 2.0
        gap = 1.5 * band
        size = (int((2 * lean + gap + 8) * HI), int((h + 4) * HI))
        tile = Image.new("L", size, 0)
        d = ImageDraw.Draw(tile)
        for k in (0, 1):
            x0 = 2 + k * gap
            pts = [(x0, h), (x0 + w, h), (x0 + w + lean, 0), (x0 + lean, 0)]
            d.polygon([(a * HI, (b + 2) * HI) for a, b in pts], fill=255)
        # the flag: a triangle against the first bar, under the band's top edge
        fx = 2 + w + lean * 0.78
        d.polygon([(fx * HI, (2 + h * 0.2) * HI), ((fx + band * 0.85) * HI, (2 + h * 0.2) * HI), ((fx - lean * 0.28) * HI, (2 + h * 0.62) * HI)], fill=255)
        self._cut(tile.rotate(-math.degrees(math.atan(SLOPE)) * 0, resample=Image.BICUBIC), x + size[0] / HI / 2, 0.0)

    def result(self) -> np.ndarray:
        img = self.img.transpose(Image.ROTATE_180) if self.s.flip else self.img
        return np.asarray(img.resize((img.width // HI, img.height // HI), Image.BOX), np.uint8)


def _lay_out(c: Canvas, variant: str) -> None:
    """Draw the design in the viewer's frame: the front end of the strip is at the left (A) or the right (B), and the lettering
    reads left to right."""
    if variant != "supersnake":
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
    gt, snake, gap, margin = 180 * scale, 124 * scale, 5 * scale, 32 * scale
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
    c.nfs_mark(rear - 130 if towards_rear > 0 else rear + 50, 26)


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
