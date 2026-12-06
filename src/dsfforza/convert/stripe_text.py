"""Side-stripe lettering of the Shelby GT500 (2010), redrawn from a font.

The converter read the car's stripe mask (the `nodamage` atlas alpha, stripes.py) from the 1024 atlas, where the "GT500" of
the side stripe is about 8 texels high: blobs. The car also has a 2048 atlas (`nodamage_lod0.xds`), where the side is a plane
mapped 1:1 (2.64 mm per texel both ways) and the lettering is 15 texels high; `fine_mask` has AtlasCache read that one, and
the lettering is redrawn exactly where it was, from a real font, at 8x and cut into the mask as antialiased holes.

The mask has one strip per side of the car. Both run front (small u) to rear along the body's rocker line, rising towards the
rear, but B's v is upside down (dv -> +y, A's -> -y), so a viewer outside the car reads each as the mask turned 180 degrees:
`Strip.flip`. The design is drawn in the viewer's frame and turned into the mask's.

Variants (`apply`):
  "sharp"      the stock stripe, its "GT 500" redrawn (applied by AtlasCache to FOR_ShelbyGT500_10)
  "supersnake" the two stock bands replaced by one band with pinstripes and "GT 500 Super Snake" cut into it, as on the
               Super Snake (research/custom-cars.md)
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ATLAS = 2048  # the coordinates below are in this atlas's texels
SLOPE = 0.0336  # |dy/dx| of the stripes' centre lines
X0, X1 = 806, 1534  # the stripes' ends in u (front, rear)
HI = 8  # supersampling

AUTO = {"for_shelbygt500_10": "sharp"}  # media -> variant applied by AtlasCache

FONT_BOLD = "C:/Windows/Fonts/ariblk.ttf"
FONT_ITALIC = "C:/Windows/Fonts/arialbi.ttf"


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

    def text(self, text: str, font_path: str, x: float, dy: float, width: float, height: float, shear: float = 0.0):
        """Cut `text` in: its ink box `width` x `height` texels, left edge at canvas x, `dy` below the centre line, tilted with it."""
        font = ImageFont.truetype(font_path, int(height * HI * 1.6))
        bb = font.getbbox(text)
        tile = Image.new("L", (bb[2] - bb[0] + 8, bb[3] - bb[1] + 8), 0)
        ImageDraw.Draw(tile).text((4 - bb[0], 4 - bb[1]), text, font=font, fill=255)
        tile = tile.crop(tile.getbbox()).resize((int(width * HI), int(height * HI)), Image.LANCZOS)
        if shear:
            tile = tile.transform(
                (tile.width + int(shear * tile.height), tile.height), Image.AFFINE, (1, shear, -shear * tile.height, 0, 1, 0), Image.BICUBIC
            )
        # the viewer sees the stripe rise towards the rear: in a flipped canvas that is to the left
        rising_right = (self.s.slope < 0) != self.s.flip
        angle = math.degrees(math.atan(SLOPE)) * (1 if rising_right else -1)
        tile = tile.rotate(angle, expand=True, resample=Image.BICUBIC)
        cx = x + width / 2
        px = int(cx * HI - tile.width / 2)
        py = int((self.cy(cx) + dy) * HI - tile.height / 2)
        hole = Image.new("L", self.img.size, 0)
        hole.paste(tile, (px, py))
        arr = np.asarray(self.img, np.int32) * (255 - np.asarray(hole, np.int32)) // 255
        self.img.paste(Image.fromarray(arr.astype(np.uint8)))
        self.draw = ImageDraw.Draw(self.img)

    def result(self) -> np.ndarray:
        img = self.img.transpose(Image.ROTATE_180) if self.s.flip else self.img
        return np.asarray(img.resize((img.width // HI, img.height // HI), Image.BOX), np.uint8)


def _lay_out(c: Canvas, variant: str) -> None:
    """Draw the design in the viewer's frame: the front end of the strip is at the left (A) or the right (B), the lettering
    reads left to right and ends (B) or starts (A) a little off the front."""
    front = c.fx(X0)
    rear = c.fx(X1)
    towards_rear = 1 if rear > front else -1  # canvas direction of the rear
    if variant == "sharp":
        a, b = sorted((front + towards_rear * 10, front + towards_rear * 134))
        c.band(-13.5, 13.5, a, b, 255)  # the cap's lettering zone filled, the text cut back in
        left = a + 10 if towards_rear > 0 else b - 10 - 98
        c.text("GT 500", FONT_BOLD, left, 0.0, 98, 15)
    elif variant == "supersnake":
        a, b = sorted((c.fx(796), c.fx(1545)))
        c.band(-22, 22, a, b, 0)  # both stock bands go
        a, b = sorted((front, rear))
        c.band(-12, 12, a, b, 255)  # the band
        c.band(-17, -14, a + 4, b - 4, 255)  # pinstripes
        c.band(14, 17, a + 4, b - 4, 255)
        block = 92 + 10 + 62  # "GT 500", a gap, "Super / Snake"
        left = front + 16 if towards_rear > 0 else front - 16 - block
        c.text("GT 500", FONT_BOLD, left, 0.0, 92, 15)
        c.text("Super", FONT_ITALIC, left + 102, -5.2, 62, 9, shear=0.18)
        c.text("Snake", FONT_ITALIC, left + 102, 5.2, 62, 9, shear=0.18)
    else:
        raise ValueError(variant)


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
    return family == "nodamage" and media.lower() in AUTO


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
