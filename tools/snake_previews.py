"""Previews of the Shelby GT500 (2010) and its two planned derivatives (research/custom-cars.md): the stock car with its
lettering redrawn, the Super Snake and Jack Rourke's Super Snake.

    PYTHONPATH=src python tools/snake_previews.py out/previews [--views front front34 side rear34 back] [--scale 320]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).parent))
import car_render as cr  # noqa: E402

MEDIA = "FOR_ShelbyGT500_10"
DROP = ("undercarriagea", "cagerace")

CARS = {
    "gt500": dict(paint="#2b62b8", stripe="#f0f0f0", variant=None, add=(), drop=DROP, rim=(70, 70, 76)),
    "supersnake": dict(paint="#2b62b8", stripe="#f0f0f0", variant="supersnake", add=(), drop=DROP, rim=(70, 70, 76)),
    # Jack Rourke's (always white): dark-grey stripes, Ford street hood, the default spoiler, the thin skirts, black wheels, black front panel
    "jack": dict(paint="#f1f1ee", stripe="#3b3b40", variant="jack", add=("hoodd", "skirtLb", "skirtRb"),
                 drop=DROP + ("hooda",), rim=(28, 28, 30), front_black=True),
}


_FRONT_TEXT = None


def _front_text():
    """Coverage of "NEED FOR SPEED" with the NFS mark after it (italic, white on the front panel)."""
    global _FRONT_TEXT
    if _FRONT_TEXT is None:
        from PIL import Image, ImageDraw, ImageFont

        # the Need for Speed font (NFS by JLTV, dafont.com/nfs-font.font: kept out of the repository, its licence is the author's);
        # italic bold Arial where it is not there
        nfs_font = Path(__file__).resolve().parent.parent / "assets" / "stripe_text" / "NFS_by_JLTV.ttf"
        font = ImageFont.truetype(str(nfs_font) if nfs_font.exists() else "C:/Windows/Fonts/arialbi.ttf", 120)
        bb = font.getbbox("NEED FOR SPEED")
        img = Image.new("L", (bb[2] - bb[0] + 150, 140), 0)
        ImageDraw.Draw(img).text((-bb[0], 10 - bb[1]), "NEED FOR SPEED", font=font, fill=255)
        mark = Image.open(Path(__file__).resolve().parent.parent / "assets" / "stripe_text" / "nfs.png").convert("L")
        mark = mark.resize((int(100 * mark.width / mark.height * 1.0), 100))
        img.paste(mark, (bb[2] - bb[0] + 20, 20), mark)
        _FRONT_TEXT = np.asarray(img.crop(img.getbbox()), np.float32) / 255
    return _FRONT_TEXT


def black_front(base, tid, pos, scene):
    hit = (scene.names[tid] == "bumperFa") & (scene.meta[tid, 0] == cr.Scene.PAINT) & (pos[:, 1] < 0.40) & (np.abs(pos[:, 0]) < 0.5)
    base[hit] = (24, 24, 26)
    # "NEED FOR SPEED" and the NFS mark on the panel's right half, as the viewer in front sees it (photographs): white on the black
    cov = _front_text()
    h, w = cov.shape
    u = (-pos[:, 0] - 0.04) / 0.40  # the viewer's right is -x
    v = (0.335 - pos[:, 1]) / 0.05
    inside = hit & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    if inside.any():
        c = cov[(v[inside] * h).astype(int), (u[inside] * w).astype(int)]
        idx = np.nonzero(inside)[0][c > 0.5]
        base[idx] = (225, 225, 228)
    return base


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--views", nargs="+", default=["front34", "front", "side", "back", "rear34"], choices=list(cr.VIEWS))
    ap.add_argument("--scale", type=int, default=320)
    ap.add_argument("--cars", nargs="+", default=list(CARS), choices=list(CARS))
    a = ap.parse_args(argv)
    for name in a.cars:
        c = CARS[name]
        paths = cr.render(MEDIA, a.views, a.out, cr.hexrgb(c["paint"]), cr.hexrgb(c["stripe"]), c["add"], c["drop"], c["rim"], a.scale,
                          black_front if c.get("front_black") else None, f"_{name}", c["variant"])
        for p in paths:
            p.replace(a.out / f"{name}_{p.stem.rsplit('_', 1)[-1]}.png")


if __name__ == "__main__":
    sys.exit(main())
