"""The garage card's rating: Forza Motorsport 4's class and performance index, and under them the felony level a chase of the car
goes to (six bars), drawn into the top right corner of the installed cars' picture.dds; in the top left one its transmission.

    python -m dsfforza.build.card_rating [--game <game folder>]

The install does it last: the numbers come from tools/batches/car-ratings.tsv (tools/car_ratings.py), the levels from the
topspeeds.lua it wrote, the transmissions from the plugin's dsfcars-gearbox.txt (none without that file). Only the corners' DXT5 blocks are replaced, so the rest of a picture keeps its quality and a second run
draws over the first.
"""

from __future__ import annotations

import argparse
import re
from functools import cache
from pathlib import Path

import numpy as np

from dsfforza.build import topspeeds
from dsfforza.formats import dds

TABLE = Path(__file__).resolve().parents[3] / "tools" / "batches" / "car-ratings.tsv"
FONT = Path(__file__).resolve().parents[1] / "game" / "fonts" / "SairaCondensed-Bold.ttf"
WIDTH, HEIGHT = 512, 256  # picture.dds
BOX = (368, 12, 460, 56)  # what is replaced: whole 4 x 4 blocks, inside the card's panel (gui_assets.PANEL)
GEARBOX_BOX = (8, 12, 60, 32)  # the transmission's: no car of the 934 reaches it (2 % of it at most)
GEARBOX_TABLE = Path("plugins") / "dsfcars-gearbox.txt"
GEARBOXES = {  # mod_gearbox.cpp's types: (what the card says, whether it is an automatic that has paddles)
    "manual": ("MANUAL", False),
    "seq": ("SEQ", False),
    "dct": ("DCT", False),
    "amt": ("AMT", False),
    "auto": ("AUTO", False),
    "tip": ("AUTO", True),
    "cvt": ("CVT", False),
    "single": ("1 SPEED", False),
}
SCALE = 8  # drawn this much larger, then reduced

# FM4's CarClasses: (the class's highest number, its letter, its colour)
CLASSES = (
    (200, "F", 0xF9D90C),
    (275, "E", 0x2A75BA),
    (350, "D", 0x4CB071),
    (425, "C", 0xF7D719),
    (500, "B", 0xFD8114),
    (600, "A", 0xC51120),
    (700, "S", 0xB7B7B7),
    (800, "R3", 0x8F8F8F),
    (875, "R2", 0x696969),
    (998, "R1", 0x3F3F3F),
    (999, "X", 0x7911D0),
)
# The top speed (mph) from which a chase of the car goes to a level: FelonyRework_takeoverTiers in felonybackupmanager.lua
LEVELS = ((250, 6), (topspeeds.FAST_MPH, 5), (topspeeds.FAST_MPH - 15, 4), (190, 3), (175, 2))
INK, OFF, ON = (20, 20, 22), (70, 72, 78), (70, 130, 255)


def car_class(rating: int) -> tuple[str, tuple[int, int, int]]:
    letter, colour = next((c, rgb) for top, c, rgb in CLASSES if rating <= top)
    return letter, (colour >> 16, colour >> 8 & 255, colour & 255)


def felony_level(mph: float) -> int:
    return next((level for least, level in LEVELS if mph >= least), 1)


def ratings(table: Path = TABLE) -> dict[str, int]:
    """{media, lower case: performance index}"""
    rows = (line.split("\t") for line in table.read_text(encoding="utf-8").splitlines() if line and line[0] != "#")
    return {row[0].lower(): int(row[1]) for row in rows}


def top_speeds(game: Path) -> dict[str, float]:
    """{media, lower case: mph} of the installed topspeeds.lua"""
    text = (Path(game) / topspeeds.OUT).read_text(encoding="utf-8")
    return {media.lower(): float(mph) for media, mph in re.findall(r'\["([^"]+)"\] = ([\d.]+)', text)}


def gearboxes(game: Path) -> dict[str, str] | None:
    """{media, lower case: type} of the installed table (a car that is not in it has a manual); None without the table."""
    path = Path(game) / GEARBOX_TABLE
    if not path.is_file():
        return None
    rows = (
        line.split("\t") for line in path.read_text(encoding="utf-8").splitlines() if line.strip() and line[0] != "#"
    )
    return {row[0].lower(): row[1].strip().lower() for row in rows if len(row) > 1}


@cache
def _gearbox(kind: str):
    from PIL import Image, ImageDraw, ImageFont

    k = SCALE
    w, h = GEARBOX_BOX[2] - GEARBOX_BOX[0], GEARBOX_BOX[3] - GEARBOX_BOX[1]
    text, paddles = GEARBOXES[kind]
    image = Image.new("RGBA", (w * k, h * k), (*INK, 0))
    draw = ImageDraw.Draw(image)
    draw.rounded_rectangle((k, k, (w - 1) * k - 1, (h - 1) * k - 1), 4 * k, fill=(*INK, 255))
    middle = h * k / 2
    font = ImageFont.truetype(str(FONT), 14 * k)
    draw.text((w * k / 2, middle), text, font=font, fill=(255, 255, 255), anchor="mm")
    if paddles:  # an arrow on each side, as the paddles sit on the wheel
        for x, way in ((9, -1), (w - 9, 1)):
            tip = (x + 2.5 * way) * k
            draw.polygon(
                (tip, middle, (x - 2.5 * way) * k, middle - 4 * k, (x - 2.5 * way) * k, middle + 4 * k), fill=(*ON, 255)
            )
    return image.resize((w, h), Image.Resampling.BOX)


@cache
def _drawn(rating: int, level: int):
    from PIL import Image, ImageDraw, ImageFont

    k = SCALE
    image = Image.new("RGBA", ((BOX[2] - BOX[0]) * k, (BOX[3] - BOX[1]) * k), (*INK, 0))
    draw = ImageDraw.Draw(image)

    def box(x0, y0, x1, y1, colour, radius):
        draw.rounded_rectangle((x0 * k, y0 * k, x1 * k - 1, y1 * k - 1), radius * k, fill=(*colour, 255))

    letter, colour = car_class(rating)
    light = 0.299 * colour[0] + 0.587 * colour[1] + 0.114 * colour[2] > 150
    font = ImageFont.truetype(str(FONT), 23 * k)
    box(1, 1, 91, 43, INK, 5)
    box(3, 3, 36, 31, colour, 4)
    draw.text((19.5 * k, 17 * k), letter, font=font, fill=INK if light else (255, 255, 255), anchor="mm")
    draw.text((63 * k, 17 * k), str(rating), font=font, fill=(255, 255, 255), anchor="mm")
    for i in range(6):
        box(4 + i * 14.4, 34, 16 + i * 14.4, 40, ON if i < level else OFF, 1.5)
    return image.resize((BOX[2] - BOX[0], BOX[3] - BOX[1]), Image.Resampling.BOX)


def stamp(picture: bytes, rating: int, level: int, gearbox: str | None = None) -> bytes:
    """The picture.dds with the rating in one corner and the transmission in the other."""
    from PIL import Image

    w, h, pixels = dds.decode_dds(picture)
    if (w, h) != (WIDTH, HEIGHT) or picture[84:88] != b"DXT5":
        raise ValueError(f"not a {WIDTH} x {HEIGHT} DXT5 picture")
    whole = Image.frombytes("RGBA", (w, h), bytes(pixels))
    out = bytearray(picture)
    size = w * h  # DXT5: a byte a pixel
    blocks = np.frombuffer(out, np.uint8, size, dds.DDS_HEADER_SIZE).reshape(h // 4, w // 4, 16)
    tags = [(BOX, _drawn(rating, level))]
    if gearbox in GEARBOXES:
        tags.append((GEARBOX_BOX, _gearbox(gearbox)))
    for box, tag in tags:
        corner = whole.crop(box)
        corner.alpha_composite(tag)
        x0, y0, x1, y1 = (v // 4 for v in box)
        new = np.frombuffer(dds.encode_dxt5(corner.tobytes(), *corner.size), np.uint8)
        blocks[y0:y1, x0:x1] = new.reshape(y1 - y0, x1 - x0, 16)
    return bytes(out)


def stamp_installed(game: Path) -> tuple[int, list[str]]:
    """(the pictures that carry a rating now, the cars that have no number or no top speed)"""
    rated, speeds, boxes = ratings(), top_speeds(game), gearboxes(game)
    done, without = 0, []
    for path in sorted((Path(game) / "dsfcars" / "cars").glob("*/picture.dds")):
        media = path.parent.name.split(".", 2)[-1].lower()
        if media not in rated or media not in speeds:
            without.append(path.parent.name)
            continue
        old = path.read_bytes()
        new = stamp(
            old, rated[media], felony_level(speeds[media]), boxes.get(media, "manual") if boxes is not None else None
        )
        if new != old:
            temporary = path.with_suffix(".tmp")
            temporary.write_bytes(new)
            temporary.replace(path)  # (a new file: an installed picture may be a hard link to the build's)
        done += 1
    return done, without


def main(argv: list[str] | None = None) -> None:
    from dsfforza.game import game_paths

    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--game", type=Path, help="the game folder")
    args = parser.parse_args(argv)
    done, without = stamp_installed(args.game or game_paths.game_dir())
    print(f"{done} garage pictures with a rating" + (f"; none for {', '.join(without)}" if without else ""))


if __name__ == "__main__":
    main()
