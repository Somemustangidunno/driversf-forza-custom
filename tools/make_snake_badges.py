"""Badge artwork for the Super Snakes, cut from photographs into assets/stripe_text/ (RGBA):

    python tools/make_snake_badges.py <super snake badge photo> <rear photo (jackgt500 7.png)>

badge_bars.png   the cobra with its "SHELBY GT500" and "SUPER SNAKE" plates (front grille and fenders), from a close photograph on black
badge_rear.png   the round "SHELBY ... SUPER SNAKE GT500" badge on the boot lid, from the rear photograph
Both are in the photograph's colours with the alpha cut round the badge.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

OUT = Path(__file__).resolve().parent.parent / "assets" / "stripe_text"


def silhouette(img: Image.Image, level: int) -> Image.Image:
    """Alpha of everything brighter than `level`, holes inside it filled, edges softened."""
    lum = img.convert("L").point(lambda v: 255 if v > level else 0)
    lum = lum.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MinFilter(5))
    flood = lum.copy()
    ImageDraw.floodfill(flood, (0, 0), 128)  # the outside
    filled = flood.point(lambda v: 0 if v == 128 else 255)
    return filled.filter(ImageFilter.GaussianBlur(1.0))


def main(bars: str, rear: str) -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    img = Image.open(bars).convert("RGB")
    alpha = silhouette(img, 40)
    box = alpha.point(lambda v: 255 if v > 128 else 0).getbbox()
    out = img.convert("RGBA")
    out.putalpha(alpha)
    out.crop(box).save(OUT / "badge_bars.png")
    # the round badge: a circle on the rear photograph (centre and radius read off jackgt500 7.png)
    photo = Image.open(rear).convert("RGB")
    cx, cy, r = 402, 336, 90
    crop = photo.crop((cx - r, cy - r, cx + r, cy + r)).resize((720, 720), Image.LANCZOS)
    crop = crop.rotate(-16, resample=Image.BICUBIC, fillcolor=(80, 80, 84))  # the photograph is taken from the side: SHELBY's arc is turned that much
    mask = Image.new("L", crop.size, 0)
    ImageDraw.Draw(mask).ellipse((6, 6, 714, 714), fill=255)
    crop = crop.convert("RGBA")
    crop.putalpha(mask.filter(ImageFilter.GaussianBlur(1.5)))
    crop.save(OUT / "badge_rear.png")


if __name__ == "__main__":
    main(*sys.argv[1:3])
