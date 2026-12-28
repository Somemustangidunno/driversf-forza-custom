"""The model logos of the player's own Need for Speed: Hot Pursuit (2010) for the nameplates (tools/batches/hp-nameplates.tsv), and its and
the Remastered's own logo for the garage cards.

`UI/IMAGES` holds them as 512 x 128 textures, 32 bits a pixel, white on nothing. Without the game the cars keep their lettering.
"""

from __future__ import annotations

import struct
from functools import cache
from pathlib import Path

import numpy as np

from dsfforza import REPO
from dsfforza.formats import dds, nfs_car

TABLE = REPO / "tools" / "batches" / "hp-nameplates.tsv"
SIZE = (512, 128)
BGRA = b"\x15\0\0\0"  # D3DFMT_A8R8G8B8, where a compressed texture has its FourCC
LEAST_HEIGHT = 12  # px on the plate: a logo that comes out lower goes on two lines
WORD_GAP = 8  # px of the texture: narrower is between letters
SEEN = 16  # the least alpha that counts as part of the logo


@cache
def table() -> dict[str, tuple[int | str, str]]:
    """{media, lower case: (the logo's texture, or "car:make:model" for that Forza car's own badge; the word under it)}"""
    rows = [
        line.split("\t") for line in TABLE.read_text(encoding="utf-8").splitlines() if line.strip() and line[0] != "#"
    ]
    return {
        row[0].lower(): (row[1] if ":" in row[1] else int(row[1], 16), row[2].strip() if len(row) > 2 else "")
        for row in rows
    }


@cache
def _logos(game: Path, again: Path | None = None) -> dict[int, np.ndarray]:
    """{the last digits of its id: RGBA, cut to what is drawn} of the logos the table names; those the 2010 game does not have (its later
    cars': the Sesto Elemento, the 959 ...) from the Remastered in the folder `again`"""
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
    for path in sorted((again / "UI").glob("**/*.BNDL")) if again and len(out) < len(wanted) else ():
        for r in nfs_car.read(path):
            number = r.id & 0xFFFFFFFF
            if r.type != nfs_car.TEXTURE or number not in wanted or number in out:
                continue
            (kind,), (w, h) = struct.unpack_from("<I", r.blocks[0], 0x2C), struct.unpack_from("<2H", r.blocks[0], 0x34)
            if kind == B8G8R8A8 and (w, h) == SIZE:
                rgba = np.frombuffer(r.blocks[1], np.uint8, w * h * 4).reshape(h, w, 4)[..., [2, 1, 0, 3]]
                ys, xs = np.nonzero(rgba[..., 3] >= SEEN)
                out[number] = rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1].copy()
    return out


# The games' own logos, in UI/GROUPS: (bundle, the last digits of the texture's id)
ORIGINAL, REMASTERED = ("623967.BNDL", 0x70E4656), ("1091124.BNDL", 0xE3C1B9E9)
B8G8R8A8 = 0x57  # DXGI's number for it, at +0x2C of a Remastered texture's header; the size is at +0x34


@cache
def game_logo(game: Path, *, remastered: bool) -> np.ndarray | None:
    """RGBA of the logo of Hot Pursuit in the folder `game`, cut to what is drawn; None when it is not there."""
    name, number = REMASTERED if remastered else ORIGINAL
    path = Path(game) / "UI" / "GROUPS" / name
    if not path.is_file():
        return None
    r = next((r for r in nfs_car.read(path) if r.id & 0xFFFFFFFF == number), None)
    if r is None:
        return None
    if remastered:
        (kind,), (w, h) = struct.unpack_from("<I", r.blocks[0], 0x2C), struct.unpack_from("<2H", r.blocks[0], 0x34)
        if kind != B8G8R8A8:
            return None
        rgba = np.frombuffer(r.blocks[1], np.uint8, w * h * 4).reshape(h, w, 4)[..., [2, 1, 0, 3]]
    else:
        fourcc, w, h, data = nfs_car.texture(r)
        if fourcc.encode("latin1") == BGRA:
            rgba = np.frombuffer(data, np.uint8, w * h * 4).reshape(h, w, 4)[..., [2, 1, 0, 3]]
        else:
            size = w * h if fourcc == "DXT5" else w * h // 2
            rgba = dds.decode_dds(dds.dds_header(w, h, 1, None, fourcc.encode()) + data[:size])[2]
            rgba = np.frombuffer(bytes(rgba), np.uint8).reshape(h, w, 4)
    ys, xs = np.nonzero(rgba[..., 3] >= SEEN)
    return rgba[ys.min() : ys.max() + 1, xs.min() : xs.max() + 1].copy()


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


def _forza_badge(car: str, make: str, model: str, under: str):
    from dsfforza import REPO
    from dsfforza.game import gui_assets as gui

    folders = (REPO / "out" / "cache" / game / car for game in ("fm4", "fh1"))
    folder = next((f for f in folders if f.is_dir()), None)
    plate = gui.emblem_nameplate(folder, car, make, model)
    if plate is not None:
        plate = gui.badge_with_line(plate, under)
        plate.kind = "plate"
    return plate


def nameplate(media: str, model: str, variant: str | None = None):
    """The car's nameplate with its real logo (a gui_assets.Image), what tells it from its namesakes under it; None without one."""
    from dsfforza.build import nfs_hp
    from dsfforza.game import gui_assets as gui

    entry = table().get(f"{media}@{variant}".lower()) or table().get(media.lower())
    if entry and isinstance(entry[0], str):
        return _forza_badge(*entry[0].split(":"), entry[1])
    game = nfs_hp.game_folder() if entry else None
    rgba = _logos(game, nfs_hp.remastered_folder()).get(entry[0]) if game else None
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
