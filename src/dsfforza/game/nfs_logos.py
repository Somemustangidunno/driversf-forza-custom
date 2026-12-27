"""The model logos of the player's own Need for Speed: Hot Pursuit (2010) for the nameplates (tools/batches/hp-nameplates.tsv).

`UI/IMAGES` holds them as 512 x 128 textures, 32 bits a pixel, white on nothing. Without the game the cars keep their lettering.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import numpy as np

from dsfforza import REPO
from dsfforza.formats import nfs_car

TABLE = REPO / "tools" / "batches" / "hp-nameplates.tsv"
SIZE = (512, 128)
BGRA = b"\x15\0\0\0"  # D3DFMT_A8R8G8B8, where a compressed texture has its FourCC
LEAST_HEIGHT = 12  # px on the plate: a logo that comes out lower goes on two lines
WORD_GAP = 8  # px of the texture: narrower is between letters
SEEN = 16  # the least alpha that counts as part of the logo


@cache
def table() -> dict[str, tuple[int, str]]:
    """{media, lower case: (the logo's texture, the word under it)}"""
    rows = [
        line.split("\t") for line in TABLE.read_text(encoding="utf-8").splitlines() if line.strip() and line[0] != "#"
    ]
    return {row[0].lower(): (int(row[1], 16), row[2].strip() if len(row) > 2 else "") for row in rows}


@cache
def _logos(game: Path) -> dict[int, np.ndarray]:
    """{the last digits of its id: RGBA, cut to what is drawn} of the logos the table names"""
    wanted, out = {logo for logo, _ in table().values()}, {}
    for path in sorted((game / "UI" / "IMAGES").glob("*/*.BNDL")):
        for r in nfs_car.read(path):
            number = r.id & 0xFFFFFFFF
            if r.type != nfs_car.TEXTURE or number not in wanted or number in out or r.blocks[0][12:16] != BGRA:
                continue
            _, w, h, data = nfs_car.texture(r)
            if (w, h) == SIZE:
                rgba = np.frombuffer(data, np.uint8, w * h * 4).reshape(h, w, 4)[..., [2, 1, 0, 3]]
                ys, xs = np.nonzero(rgba[..., 3] >= SEEN)
                out[number] = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1].copy()
        if len(out) == len(wanted):
            break
    return out


def _on_two_lines(rgba: np.ndarray) -> np.ndarray:
    """A long logo cut at the widest gap about its middle, the second part under the first. As it is without a gap."""
    w = rgba.shape[1]
    empty = (rgba[..., 3] < SEEN).all(0)
    best, start = (0, 0), None
    for x in range(w * 3 // 10, w * 7 // 10):
        if empty[x]:
            start = x if start is None else start
            best = max(best, (x - start + 1, start))
        else:
            start = None
    if best[0] < WORD_GAP:
        return rgba
    parts = []
    for part in (rgba[:, : best[1]], rgba[:, best[1] + best[0] :]):
        ys, xs = np.nonzero(part[..., 3] >= SEEN)
        parts.append(part[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1])
    wide, gap = max(p.shape[1] for p in parts), rgba.shape[0] // 6
    out = np.zeros((parts[0].shape[0] + gap + parts[1].shape[0], wide, 4), np.uint8)
    top = 0
    for part in parts:
        left = (wide - part.shape[1]) // 2
        out[top : top + part.shape[0], left : left + part.shape[1]] = part
        top += part.shape[0] + gap
    return out


def nameplate(media: str, model: str):
    """The car's nameplate with its real logo (a gui_assets.Image), what tells it from its namesakes under it; None without one."""
    from dsfforza.build import nfs_hp
    from dsfforza.game import gui_assets as gui

    entry = table().get(media.lower())
    game = nfs_hp.game_folder() if entry else None
    rgba = _logos(game).get(entry[0]) if game else None
    if rgba is None:
        return None
    width, height = gui.EMBLEM_PLATE_BOX
    if rgba.shape[0] * width / rgba.shape[1] < LEAST_HEIGHT and height >= 2 * LEAST_HEIGHT:
        rgba = _on_two_lines(rgba)
    plate = gui.Image.from_array(rgba).fit(*gui.EMBLEM_PLATE_BOX)
    under = (entry[1], gui.split_label(model)[1]) if entry[1] != "-" else ()
    plate = gui.badge_with_line(plate, " ".join(x for x in under if x))
    plate.kind = "plate"
    return plate
