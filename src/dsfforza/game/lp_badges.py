"""Nameplates for the LP Lamborghinis in the style of DSF's own Murcielago LP 670-4 SV (the user's reference, 2026-12-28): the name in light letters,
under it the car's own silver LP badge with black characters. Forza's badge has them grey on silver, which a nameplate of 98 x 34 loses.
In tools/batches/nameplate-badges.tsv: "lp:N" (the badge's number on the car), "lp:N+M" (the script M on a line of its own) or "lp:700" (the
Aventador LP 700-4 wears none: the Gallardo LP 570-4's, its 7 and 0 moved over the 5), and the name."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont

FONT = Path(__file__).resolve().parent / "fonts" / "Barlow-Medium.ttf"
DONOR = "LAM_GallardoLP570_11"  # of the "700", on the Aventador's disc
INK, PLATE, FOUR = 14.0, 196.0, 250.0  # the reference's: black characters, silver, a white 4
INK_AT, PLATE_AT = (
    0.87,
    0.96,
)  # of the plate's own brightness: the characters are at 0.80 to 0.84, the plate at 0.98 to 1.01 (both badges)
LEAN = 0.31  # px to the left a row down: the characters' slant
SCALE = 6  # composed this much larger than the plate


def _shares(badge: np.ndarray) -> np.ndarray:
    """Each pixel's brightness as a share of the plate's there (its shading fitted by a quadratic over the plate's pixels)."""
    lum, on = badge[..., :3].astype(float).mean(2), badge[..., 3] >= 200
    h, w = lum.shape
    y, x = np.nonzero(on)
    v, x, y = lum[on], x / w, y / h
    terms = np.stack([np.ones(len(x)), x, y, x * x, y * y, x * y], 1)
    plate = v > np.percentile(v, 40)
    for _ in range(12):
        fit = np.linalg.lstsq(terms[plate], v[plate], rcond=None)[0]
        plate = v > terms @ fit - 8
    out = np.ones((h, w))
    out[on] = v / (terms @ fit)
    return out


def _seven_hundred(ink: np.ndarray) -> np.ndarray:
    """LP 570-4's characters (0 to 1) as LP 700-4: the 7 and 0 a digit to the left, over the 5; the last 0 stays."""
    h, w = ink.shape
    y, x = np.mgrid[:h, :w]
    u = np.round(x + LEAN * (y - h / 2)).astype(int)  # along the characters' slant
    filled = np.bincount(u[(u >= 0) & (u < w)], weights=ink[(u >= 0) & (u < w)], minlength=w) > 0.75
    edges = np.flatnonzero(np.diff(np.concatenate([[0], filled.astype(int), [0]])))
    runs = [(a, b) for a, b in zip(edges[::2], edges[1::2], strict=True) if b - a > 2]
    five = next(r for r in runs if r[0] > 0.27 * w)
    dash = next(r for r in runs if r[0] > 0.68 * w)
    zero = [r for r in runs if r[1] < dash[0]][-1]
    if zero[1] - zero[0] > 0.2 * w:  # the 7 and the 0 touch
        zero = (zero[1] - (five[1] - five[0]) + 1, zero[1])
    step = zero[1] - zero[0] + 2
    out = ink.copy()
    moved = np.zeros_like(ink)
    moved[:, :-step] = ink[:, step:]
    span = (u >= five[0] - 2) & (u < zero[0] - 1)
    out[span] = moved[span]
    return out


def _inside(walls: np.ndarray, start: int) -> np.ndarray:
    """The largest area from column `start` on that the walls (the 4's outline) shut off from the outside (the plate is open to it)."""
    field = Image.fromarray(np.pad(np.where(walls, 0, 255).astype("u1"), 1, constant_values=255)).copy()
    ImageDraw.floodfill(field, (0, 0), 1)
    best, area = np.zeros(walls.shape, bool), 0
    while (left := np.argwhere(np.asarray(field)[1:-1, 1 + start : -1] == 255)).size:
        ImageDraw.floodfill(field, (int(left[0][1]) + 1 + start, int(left[0][0]) + 1), 2)
        shut = np.asarray(field)[1:-1, 1:-1] == 2
        if shut.sum() > area:
            best, area = shut, shut.sum()
        field = field.point([0, 1, 3, *range(3, 256)])  # looked at
    return best


def _inked(badge: np.ndarray, *, seven_hundred: bool = False) -> Image.Image:
    ink = np.clip((PLATE_AT - _shares(badge)) / (PLATE_AT - INK_AT), 0, 1)
    ink[badge[..., 3] < 200] = 0
    h, w = ink.shape
    four = _inside(ink > 0.45, int(0.76 * w))
    if seven_hundred:
        ink = _seven_hundred(ink)
    tone = np.where(four, FOUR, PLATE - 24 * (np.arange(h)[:, None] / h))
    tone = tone + (INK - tone) * ink
    return Image.fromarray(np.dstack([np.repeat(tone[..., None], 3, 2), badge[..., 3]]).clip(0, 255).astype("u1"))


def _white(script: np.ndarray) -> Image.Image:
    out = script.copy()
    out[..., :3] = 245
    return Image.fromarray(out.astype("u1"))


def _name(text: str, height: int) -> Image.Image:
    font = ImageFont.truetype(str(FONT), height)
    left, top, right, bottom = font.getbbox(text)
    out = Image.new("RGBA", (right - left + 2, bottom - top + 2), (245, 245, 245, 0))
    ImageDraw.Draw(out).text((1 - left, 1 - top), text, font=font, fill=(245, 245, 245, 255))
    return out


def _to(image: Image.Image, *, width: int = 0, height: int = 0) -> Image.Image:
    k = min(v for v in (width / image.width, height / image.height) if v)
    return image.resize((max(1, round(image.width * k)), max(1, round(image.height * k))), Image.Resampling.LANCZOS)


def plate(which: str, name: str, badges: list[np.ndarray], box: tuple[int, int]) -> np.ndarray:
    """RGBA of the nameplate, no larger than `box`. `badges`: the car's (the donor's for "700")."""
    numbers = [0] if which == "700" else [int(n) for n in which.split("+")]
    badge = _inked(np.asarray(badges[numbers[0]]), seven_hundred=which == "700")
    wide, high = box[0] * SCALE, box[1] * SCALE
    if len(numbers) == 1:  # the name over the badge
        lower = _to(badge, width=wide, height=high * 0.5)
        upper = _to(_name(name, 160), width=wide * 0.88, height=high - lower.height - SCALE)
    else:  # the name and the badge over the script, as Hot Pursuit's Superleggera
        lower = _to(_white(np.asarray(badges[numbers[1]])), width=wide, height=high * 0.5)
        words, half = _name(name, 160), (wide - 2 * SCALE) // 2
        left, right = _to(words, width=half, height=high * 0.45), _to(badge, width=half, height=high * 0.45)
        upper = Image.new(
            "RGBA", (left.width + 2 * SCALE + right.width, max(left.height, right.height)), (245, 245, 245, 0)
        )
        upper.paste(left, (0, (upper.height - left.height) // 2))
        upper.paste(right, (left.width + 2 * SCALE, (upper.height - right.height) // 2))
    out = Image.new("RGBA", (max(upper.width, lower.width), upper.height + SCALE + lower.height), (128, 128, 128, 0))
    out.paste(upper, ((out.width - upper.width) // 2, 0))
    out.paste(lower, ((out.width - lower.width) // 2, upper.height + SCALE))
    pre = np.asarray(out).astype(float)
    pre[..., :3] *= pre[..., 3:] / 255
    size = max(1, round(out.width / SCALE)), max(1, round(out.height / SCALE))
    small = np.dstack(
        [np.asarray(Image.fromarray(pre[..., c].astype("f4")).resize(size, Image.Resampling.BOX)) for c in range(4)]
    )
    small[..., :3] *= 255 / np.maximum(small[..., 3:], 1)
    return small.clip(0, 255).astype("u1")
