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
import car_render as cr

MEDIA = "FOR_ShelbyGT500_10"
DROP = ("undercarriagea", "cagerace")

CARS = {
    "gt500": {"paint": "#2b62b8", "stripe": "#f0f0f0", "variant": None, "add": (), "drop": DROP, "rim": (70, 70, 76)},
    "supersnake": {
        "paint": "#2b62b8",
        "stripe": "#f0f0f0",
        "variant": "supersnake",
        "add": (),
        "drop": DROP,
        "rim": (70, 70, 76),
        "badges": True,
    },
    # Jack Rourke's (always white): dark-grey stripes, Ford street hood, the default spoiler, the thin skirts, black wheels, black front panel
    "jack": {
        "paint": "#f1f1ee",
        "stripe": "#3b3b40",
        "variant": "jack",
        "add": ("hoodd", "skirtLb", "skirtRb"),
        "drop": DROP + ("hooda",),
        "rim": (28, 28, 30),
        "front_black": True,
        "badges": True,
    },
}


_FRONT_TEXT = None


def _front_text():
    """Coverage of "NEED FOR SPEED" with the NFS mark after it: the photographed lettering is wide and airy (letters spaced, set a little wide)."""
    global _FRONT_TEXT  # noqa: PLW0603
    if _FRONT_TEXT is None:
        from PIL import Image, ImageDraw, ImageFont

        # the Need for Speed font (NFS by JLTV, dafont.com/nfs-font.font: kept out of the repository, its licence is the author's);
        # italic bold Arial where it is not there
        nfs_font = Path(__file__).resolve().parent.parent / "assets" / "stripe_text" / "NFS_by_JLTV.ttf"
        font = ImageFont.truetype(str(nfs_font) if nfs_font.exists() else "C:/Windows/Fonts/arialbi.ttf", 100)
        track = 34  # px added after every letter, at 100 px
        words = "NEED FOR SPEED"
        x, glyphs = 0, []
        for ch in words:
            w = font.getlength(ch)
            glyphs.append((ch, x))
            x += w + (track if ch != " " else track * 0.6)
        img = Image.new("L", (int(x) + 260, 150), 0)
        d = ImageDraw.Draw(img)
        for ch, gx in glyphs:
            d.text((gx, 10), ch, font=font, fill=255)
        text = img.crop(img.getbbox())
        text = text.resize((int(text.width * 1.18), text.height), Image.LANCZOS)  # a little wide
        mark = Image.open(Path(__file__).resolve().parent.parent / "assets" / "stripe_text" / "nfs.png").convert("L")
        mark = mark.resize((int(text.height * 1.1 * mark.width / mark.height), int(text.height * 1.1)), Image.LANCZOS)
        out = Image.new("L", (text.width + 40 + mark.width, int(text.height * 1.1)), 0)
        out.paste(text, (0, int((out.height - text.height) / 2)))
        out.paste(mark, (text.width + 40, 0), mark)
        _FRONT_TEXT = np.asarray(out, np.float32) / 255
    return _FRONT_TEXT


def black_front(base, tid, pos, scene):
    hit = (
        (scene.names[tid] == "bumperFa")
        & (scene.meta[tid, 0] == cr.Scene.PAINT)
        & (pos[:, 1] < 0.40)
        & (np.abs(pos[:, 0]) < 0.5)
    )
    base[hit] = (24, 24, 26)
    # "NEED FOR SPEED" and the NFS mark on the panel's right half, as the viewer in front sees it (photographs): white on the black
    cov = _front_text()
    h, w = cov.shape
    u = (-pos[:, 0] - 0.03) / 0.44  # the viewer's right is -x
    v = (0.345 - pos[:, 1]) / (0.44 * h / w)
    inside = hit & (u >= 0) & (u < 1) & (v >= 0) & (v < 1)
    if inside.any():
        c = cov[(v[inside] * h).astype(int), (u[inside] * w).astype(int)]
        idx = np.nonzero(inside)[0][c > 0.5]
        base[idx] = (
            245,
            247,
            250,
        )  # the photographs: mid grey on the black panel; the shading takes it down to about 135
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
    global _BADGES  # noqa: PLW0603
    if _BADGES is None:
        bars = np.asarray(Image.open(ART / "badge_bars.png").convert("RGBA"), np.float32)
        rear = np.asarray(Image.open(ART / "badge_rear.png").convert("RGBA"), np.float32)
        h = 0.075
        _BADGES = [
            (
                bars,
                (0.29, 0.49, -2.27),
                (-1, 0, 0),
                (0, 0, 1),
                h * 917 / 570,
                h,
            ),  # the grille (the viewer in front reads -x as right)
            (
                bars,
                (-0.93, 0.50, -0.88),
                (0, 0, 1),
                (1, 0, 0),
                0.10,
                0.062,
            ),  # the fender on the -x side (read towards +z)
            (bars, (0.93, 0.50, -0.88), (0, 0, -1), (1, 0, 0), 0.10, 0.062),  # the fender on the +x side
            (
                rear,
                (0.0, 0.739, 2.28),
                (1, 0, 0),
                (0, 0, 1),
                0.165,
                0.165,
            ),  # the boot lid: the stock GT500 badge's size and place
        ]
    return _BADGES


def badges(base, tid, pos, scene):
    for art, centre, right, normal, w, h in _badges():
        d = pos - np.asarray(centre)
        on_plane = np.abs(d @ np.asarray(normal, float)) < (
            0.18 if centre[2] > 0 else 0.06
        )  # (the boot lid's face slopes)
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
    ap.add_argument(
        "--views", nargs="+", default=["front34", "front", "side", "back", "rear34"], choices=list(cr.VIEWS)
    )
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

        paths = cr.render(
            MEDIA,
            a.views,
            a.out,
            cr.hexrgb(c["paint"]),
            cr.hexrgb(c["stripe"]),
            c["add"],
            c["drop"],
            c["rim"],
            a.scale,
            extra if extras else None,
            f"_{name}",
            c["variant"],
            badge_skip if c.get("badges") else None,
        )
        for p in paths:
            p.replace(a.out / f"{name}_{p.stem.rsplit('_', 1)[-1]}.png")


if __name__ == "__main__":
    sys.exit(main())
