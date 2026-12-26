"""Cuts the "GT 500" and "Super Snake" lettering of the Super Snake's side stripe out of a photo of the car into
assets/stripe_text/ (white coverage on black, levelled), for stripe_text.py.

    python tools/extract_snake_text.py "path/to/jackgt500 8.png"

The photo (Supercars.net, 2011, a white Super Snake from the side) has the stripe rising 2.3 degrees to the rear; the text is
white (about 225) on the dark-grey band (about 75).
"""

from __future__ import annotations

import itertools
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

OUT = Path(__file__).resolve().parent.parent / "assets" / "stripe_text"
SLOPE = 0.04  # the band's rise per pixel towards the rear in the photo
BAND_X = (
    918,
    931,
)  # photo columns clear of lettering (it ends at 915; the door gap is at 935), where the band's rows are measured
TEXT_X = (595, 930)


def main(photo: str) -> None:
    gray = Image.open(photo).convert("L")
    leveled = gray.rotate(-math.degrees(math.atan(SLOPE)), resample=Image.BICUBIC, center=(760, 505), fillcolor=0)
    g = np.asarray(leveled, np.float32)
    col = g[440:580, BAND_X[0] : BAND_X[1]].mean(1)
    dark = np.nonzero(col < 120)[0] + 440
    # the longest run of dark rows is the band
    runs, start = [], dark[0]
    for a, b in itertools.pairwise(dark):
        if b != a + 1:
            runs.append((start, a))
            start = b
    runs.append((start, dark[-1]))
    top, bottom = max(runs, key=lambda r: r[1] - r[0])
    print("band rows", top, bottom, "height", bottom - top + 1)
    zone = g[top + 2 : bottom - 1, TEXT_X[0] : TEXT_X[1]]
    cover = np.clip((zone - 125) / (190 - 125), 0, 1)
    cols = np.nonzero(cover.max(0) > 0.3)[0]
    # split the two words at the widest gap
    gaps = [(b - a, a, b) for a, b in itertools.pairwise(cols) if b - a > 2]
    width, a, b = max(gaps)
    print("gap", width, "at", a + TEXT_X[0], b + TEXT_X[0])
    OUT.mkdir(parents=True, exist_ok=True)
    for name, lo, hi in (("gt500", cols[0], a), ("supersnake", b, cols[-1])):
        part = cover[:, lo : hi + 1]
        rows = np.nonzero(part.max(1) > 0.3)[0]
        part = part[rows[0] : rows[-1] + 1]
        Image.fromarray((part * 255).astype(np.uint8)).save(OUT / f"{name}.png")
        print(name, part.shape[::-1], "px; band is", bottom - top + 1, "px high")


if __name__ == "__main__":
    main(sys.argv[1])
