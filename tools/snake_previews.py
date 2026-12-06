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
    "supersnake": dict(paint="#2b62b8", stripe="#f0f0f0", variant="supersnake", add=(), drop=DROP, rim=(70, 70, 76), badges=True),
    # Jack Rourke's (always white): dark-grey stripes, Ford street hood, the default spoiler, the thin skirts, black wheels, black front panel
    "jack": dict(paint="#f1f1ee", stripe="#3b3b40", variant="jack", add=("hoodd", "skirtLb", "skirtRb"),
                 drop=DROP + ("hooda",), rim=(28, 28, 30), front_black=True, badges=True),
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


ART = Path(__file__).resolve().parent.parent / "assets" / "stripe_text"
_BADGES = None


def badge_skip(name, tech, c):
    """The stock cobra badges (fenders, grille) and the boot lid's round badge are left out where the Super Snake's go."""
    return (
        (name == "body" and tech == "emblem")
        or (name == "bumperFa" and tech in ("emblem", "badge"))
        or (name == "trunk" and tech in ("emblem", "badge") and abs(c[0]) < 0.10 and c[1] < 0.83)
    )


def _badges():
    """(art, centre, right, normal, width, height) of the Super Snake badges: the cobra with its plates on the grille and each fender, the
    round badge on the boot lid (photographs)."""
    global _BADGES
    if _BADGES is None:
        bars = np.asarray(Image.open(ART / "badge_bars.png").convert("RGBA"), np.float32)
        rear = np.asarray(Image.open(ART / "badge_rear.png").convert("RGBA"), np.float32)
        h = 0.075
        _BADGES = [
            (bars, (0.29, 0.49, -2.27), (-1, 0, 0), (0, 0, 1), h * 917 / 570, h),  # the grille (the viewer in front reads -x as right)
            (bars, (-0.93, 0.50, -0.88), (0, 0, 1), (1, 0, 0), 0.10, 0.062),  # the fender on the -x side (read towards +z)
            (bars, (0.93, 0.50, -0.88), (0, 0, -1), (1, 0, 0), 0.10, 0.062),  # the fender on the +x side
            (rear, (0.0, 0.765, 2.31), (1, 0, 0), (0, 0, 1), 0.095, 0.095),  # the boot lid
        ]
    return _BADGES


def badges(base, tid, pos, scene):
    for art, centre, right, normal, w, h in _badges():
        d = pos - np.asarray(centre)
        on_plane = np.abs(d @ np.asarray(normal, float)) < (0.18 if centre[2] > 0 else 0.06)  # (the boot lid's face slopes)
        if normal[0]:  # a fender: only its own side
            on_plane &= pos[:, 0] * centre[0] > 0
        u = d @ np.asarray(right, float) / w + 0.5
        v = 0.5 - d[:, 1] / h
        inside = on_plane & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
        if not inside.any():
            continue
        ah, aw = art.shape[:2]
        px = art[(v[inside] * ah).astype(int), (u[inside] * aw).astype(int)]
        idx = np.nonzero(inside)[0][px[:, 3] > 128]
        base[idx] = px[px[:, 3] > 128][:, :3]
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
        extras = [f for f, on in ((black_front, c.get("front_black")), (badges, c.get("badges"))) if on]

        def extra(base, tid, pos, scene, extras=extras):
            for f in extras:
                base = f(base, tid, pos, scene)
            return base

        paths = cr.render(MEDIA, a.views, a.out, cr.hexrgb(c["paint"]), cr.hexrgb(c["stripe"]), c["add"], c["drop"], c["rim"], a.scale,
                          extra if extras else None, f"_{name}", c["variant"], badge_skip if c.get("badges") else None)
        for p in paths:
            p.replace(a.out / f"{name}_{p.stem.rsplit('_', 1)[-1]}.png")


if __name__ == "__main__":
    sys.exit(main())
