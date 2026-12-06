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
    # Jack Rourke's: white body, dark-grey stripes, Ford street hood, Roush wing, the thin skirts, black wheels, black front panel
    "jack": dict(paint="#f1f1ee", stripe="#3b3b40", variant="supersnake", add=("hoodd", "wingf", "skirtLb", "skirtRb"),
                 drop=DROP + ("hooda", "winga"), rim=(28, 28, 30), front_black=True),
}


def black_front(base, tid, pos, scene):
    hit = (scene.names[tid] == "bumperFa") & (scene.meta[tid, 0] == cr.Scene.PAINT) & (pos[:, 1] < 0.40) & (np.abs(pos[:, 0]) < 0.5)
    base[hit] = (24, 24, 26)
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
