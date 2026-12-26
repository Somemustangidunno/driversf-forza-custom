"""Cars of a new list that are cars already installed under another media name.

A source can carry a car again under a name a little different from the one installed (FM3's `HON_FitSportIE_09` is FM4's
`HON_FitSport_09` with more power, the same model files). Candidates come from the localised names: the same maker and a model
name at least 0.8 alike (`difflib`, letters and digits only), any year. Each candidate is then compared by its files, extracted
in out/cache/<game>/<media>/:

  * every model and texture file byte-identical: the same car ("files");
  * the body atlas (nodamage.xds) alike, 64x64 thumbnails within LIVERY_SAME mean difference: the same car in the same
    livery ("livery");
  * otherwise another car or another livery of it, which is kept (a race car in another season's livery, a Forza edition).

A pair whose files aren't extracted yet is reported as unchecked.

    uv run python -m dsfforza.build.duplicates --list tools/batches/fm3.txt --game FM3 [--game-dir "E:/Driver San Francisco"]
"""

from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
from pathlib import Path

from dsfforza import REPO

LIVERY_SAME = 6.0  # mean absolute difference (0..255) of the body atlases' 64x64 thumbnails; different liveries are 40+
NAME_ALIKE = 0.8
MODEL_FILES = ("*.carbin", "*.xds")


def norm(text: str | None) -> str:
    text = (text or "").lower().replace("ë", "e").replace("é", "e")
    return re.sub(r"[^a-z0-9]", "", text)


def installed(game_dir: Path) -> list[dict]:
    """{key, media, game, make, year, names} of every installed car (dsfcars/cars/*/car.json)."""
    out = []
    for path in sorted((Path(game_dir) / "dsfcars" / "cars").glob("*/car.json")):
        car = json.loads(path.read_text(encoding="utf-8"))
        names = car.get("names") or {}
        key = path.parent.name
        parts = key.split(".", 2)
        if len(parts) != 3:
            continue
        out.append(
            {
                "key": key,
                "game": parts[1],
                "media": parts[2],
                "make": norm(names.get("make")),
                "year": names.get("year"),
                "names": [n for n in (names.get("display"), names.get("model")) if n],
            }
        )
    return out


def candidates(new: dict[str, dict], cars: list[dict]) -> list[tuple[str, dict, float]]:
    """(new media, installed car, name likeness) of each new car's alike installed cars, best first."""
    out = []
    for media, names in sorted(new.items()):
        make = norm(names.get("make"))
        mine = [norm(n) for n in (names.get("display"), names.get("model_short")) if n]
        for car in cars:
            if not make or car["make"][:4] != make[:4]:
                continue
            best = max(
                (difflib.SequenceMatcher(None, a, norm(b)).ratio() for a in mine for b in car["names"]), default=0.0
            )
            if best >= NAME_ALIKE:
                out.append((media, car, best))
    return out


def _hashes(folder: Path) -> dict[str, str]:
    return {
        f.name.lower(): hashlib.md5(f.read_bytes()).hexdigest() for pattern in MODEL_FILES for f in folder.glob(pattern)
    }


def _thumb(folder: Path):
    import numpy as np
    from PIL import Image

    from dsfforza.formats import xds

    blocks, w, h, fourcc = xds.untile((folder / "nodamage.xds").read_bytes())
    image = Image.frombytes("RGBA", (w, h), bytes(xds.decode_rgba(blocks, w, h, fourcc))).convert("RGB")
    return np.asarray(image.resize((64, 64)), dtype=np.float64)


def compare(a: Path, b: Path) -> tuple[str, float | None]:
    """("files" | "livery" | "different" | "unchecked", the atlas difference)."""
    if not (a / "nodamage.xds").exists() or not (b / "nodamage.xds").exists():
        return "unchecked", None
    ha, hb = _hashes(a), _hashes(b)
    if ha and ha == {k: v for k, v in hb.items() if k in ha} and set(ha) <= set(hb):
        return "files", 0.0
    diff = float(abs(_thumb(a) - _thumb(b)).mean())
    return ("livery" if diff <= LIVERY_SAME else "different"), diff


def check(new: dict[str, dict], game: str, game_dir: Path, cache: Path) -> list[dict]:
    """Every candidate pair with its verdict. The new list's own cars are compared with each other too."""
    cars = installed(game_dir)
    own = [
        {
            "key": f"new.{game.lower()}.{m}",
            "game": game.lower(),
            "media": m,
            "make": norm(n.get("make")),
            "year": n.get("year"),
            "names": [x for x in (n.get("display"), n.get("model_short")) if x],
        }
        for m, n in new.items()
    ]
    rows = []
    for media, car, alike in candidates(new, cars + own):
        if car["media"] == media or (car["key"].startswith("new.") and car["media"] < media):
            continue  # itself, or a pair of new cars seen the other way round
        verdict, diff = compare(Path(cache) / game.lower() / media, Path(cache) / car["game"] / car["media"])
        rows.append(
            {"media": media, "other": car["key"], "alike": round(alike, 2), "verdict": verdict, "atlas_diff": diff}
        )
    return rows


def main(argv: list[str] | None = None) -> None:
    from dsfforza.formats import forza_strings

    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--list", type=Path, required=True, help="a car list (MEDIA@game per line, # comments)")
    p.add_argument("--game", required=True, help="the list's source game (FM3)")
    p.add_argument("--game-dir", type=Path, default=Path("E:/Driver San Francisco"))
    p.add_argument("--cache", type=Path, default=REPO / "out" / "cache")
    p.add_argument("--iso", type=Path, action="append", help="disc images (default: assets/*.iso)")
    args = p.parse_args(argv)
    media = [
        line.split("#", 1)[0].strip().split("@", 1)[0]
        for line in args.list.read_text(encoding="utf-8").splitlines()
        if line.split("#", 1)[0].strip()
    ]
    isos = args.iso or sorted((REPO / "assets").glob("*.iso"))
    gamedb = REPO / "out" / "db" / f"{args.game.lower()}_gamedb.slt"
    new = forza_strings.car_names(args.game, media, gamedb=gamedb, isos=isos)
    rows = check(new, args.game, args.game_dir, args.cache)
    order = {"files": 0, "livery": 1, "unchecked": 2, "different": 3}
    for r in sorted(rows, key=lambda r: (order[r["verdict"]], r["media"])):
        diff = "" if r["atlas_diff"] is None else f" atlas {r['atlas_diff']:.1f}"
        print(f"{r['verdict']:9s} {r['media']:28s} {r['other']:40s} name {r['alike']:.2f}{diff}")
    dupes = sorted({r["media"] for r in rows if r["verdict"] in ("files", "livery")})
    print(f"\n{len(dupes)} duplicates: {' '.join(dupes) or '-'}")


if __name__ == "__main__":
    main()
