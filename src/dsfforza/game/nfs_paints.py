"""The factory paints of the cars of Need for Speed: Hot Pursuit (2010), from the user's own copy (research/nfs-hp.md).

A car's file (VEHICLES/VEH_<id>_MS.BIN) has a record a paint: its colours in linear light (in the shade at 0x20, in the light at 0x30), the
swatch the car select shows for it (0x40) and how much metal is in it (0x94). Of a two-tone paint and of one with stripes the second colour is
on the swatch only. The game's "custom colour" is no record."""

from __future__ import annotations

import io
import math
import struct
from dataclasses import dataclass, replace
from functools import lru_cache
from pathlib import Path

import numpy as np
from PIL import Image

from dsfforza.convert.paint import linear_to_srgb
from dsfforza.formats import dds, nfs_car

RECORD, KIND = 0x13, 0x1C64B  # the resource type of a record, and what a paint's first import is
SWATCHES = "UI/IMAGES/CARSELECT"
TWO_TONE = range(0xA56CC, 0xA56D4)  # the swatches with the second colour in their upper half
STRIPED = range(0xA56C3, 0xA56CB)  # and with a stripe across their middle
LOW = 0xFFFFFF  # of an id: the rest says which kind of thing it is
BLACK = (12, 12, 14)
IN_LIGHT, WHITE = 0.3, 0.7  # a share, and of linear light; TODO(fit): by eye, against the game's own pictures
SWATCH_OFF = 60  # of 255 a channel


@dataclass(frozen=True)
class CarPaint:
    rgb: tuple[int, int, int]
    metallic: bool
    second: tuple[int, int, int] | None  # the other colour of a two-tone paint, a stripe's


def _srgb(linear) -> tuple[int, int, int]:
    return tuple(round(linear_to_srgb(float(v)) * 255) for v in linear)


@lru_cache(maxsize=1)
def _swatches(game: Path) -> dict[int, np.ndarray]:
    out = {}
    for path in sorted((game / SWATCHES).glob("RACERTIER*.BNDL")):
        for r in nfs_car.read(path):
            low = r.id & LOW
            if r.type == nfs_car.TEXTURE and (low in TWO_TONE or low in STRIPED) and low not in out:
                fourcc, w, h, data = nfs_car.texture(r)
                size = w // 4 * (h // 4) * (8 if fourcc == "DXT1" else 16)
                image = Image.open(io.BytesIO(dds.dds_header(w, h, 1, None, fourcc.encode()) + data[:size]))
                out[low] = np.asarray(image.convert("RGBA"))
    return out


def _second(game: Path, swatch: int) -> tuple[int, int, int] | None:
    image = _swatches(game).get(swatch)
    if image is None:
        return None
    h, w = image.shape[:2]
    rows = (0.3, 0.42) if swatch in TWO_TONE else (0.45, 0.58)  # clear of the gloss at the top
    texels = image[round(rows[0] * h) : round(rows[1] * h), round(0.4 * w) : round(0.55 * w)].reshape(-1, 4)
    rgb = tuple(int(v) for v in np.median(texels[texels[:, 3] > 200][:, :3], axis=0))
    return BLACK if max(rgb) < 60 else rgb


def paints(game: Path, car: int) -> list[CarPaint]:
    """In the file's order."""
    out = []
    for r in nfs_car.read(Path(game) / "VEHICLES" / f"VEH_{car}_MS.BIN"):
        if r.type != RECORD or not r.imports or r.imports[0][0] & LOW != KIND:
            continue
        block = r.blocks[0]
        shade, light = np.frombuffer(block, "<f4", 3, 0x20), np.frombuffer(block, "<f4", 3, 0x30)
        metallic = struct.unpack_from("<f", block, 0x94)[0] > 0.01
        # a paint is its light colour only where it faces the sun: the game's own pictures show all but the whites near the other
        colour = light if light.min() > WHITE else (1 - IN_LIGHT) * shade + IN_LIGHT * light
        out.append(CarPaint(_srgb(colour), metallic, _second(Path(game), struct.unpack_from("<I", block, 0x40)[0])))
    # a swatch is drawn more garish than the paint: the car's own paint of that colour, where it has one
    plain = [p.rgb for p in out]
    for i, p in enumerate(out):
        if (
            p.second is not None
            and p.second != BLACK
            and (near := min(plain, key=lambda c: math.dist(c, p.second))) != p.rgb
        ):
            out[i] = replace(p, second=near) if math.dist(near, p.second) < SWATCH_OFF else p
    return out
