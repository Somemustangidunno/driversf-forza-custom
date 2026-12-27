"""Fill in tools/asi/dsfcars-gearbox.txt's ratio columns: the gears of a 7- or 8-speed car that DSF's six-gear
box has no room for (handling.dsf_gearbox keeps the first five and the top gear). Needs the extracted gamedbs in
out/cache; run it again after adding cars or changing dsf_gearbox.

    uv run python tools/gearbox_ratios.py out/build/work
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
from dsfforza.build import handling, port_car  # noqa: E402
from dsfforza.formats import chnk  # noqa: E402

TABLE = REPO / "tools" / "asi" / "dsfcars-gearbox.txt"


def built_gears(path: Path) -> tuple[float, float]:
    """The fifth and sixth gear ratio of a built car (its VO3D's p280 and p281)."""
    with path.open("rb") as f:
        entries = list(chnk.read_chunk(f).entries)
        while entries:
            entry = entries.pop()
            if entry.tag == "VO3D":
                params = handling.VO3D.parse(port_car.payload(f, entry)).params
                return params[280], params[281]
            entries += getattr(entry, "children", None) or []
    raise ValueError("no VO3D")


def missing_ratios(car: handling.ForzaCar, fifth: float, sixth: float) -> list[float]:
    """The dropped gears' ratios in the built car's units, lowest first."""
    if len(car.gears) <= handling.MAX_GEARS:
        return []
    kept = handling.dsf_gearbox(car)[0]
    # Not dsf_gearbox's top two gears: a host's own gearing, which is the car's first six.
    if abs(sixth / fifth / (kept[5] / kept[4]) - 1) > 0.01:
        return [sixth * car.gears[5] / g for g in car.gears[handling.MAX_GEARS :]]
    dropped = car.gears[handling.MAX_GEARS - 1 : -1]
    reference = min(car.gears, key=lambda g: abs(g - 1.0))
    # dsf_gearbox takes its reference from the whole gear set, so one dropped gear at a time stands in for the top gear
    # beside the reference gear and gets the ratio it would have had.
    out = []
    for gear in dropped:
        one = dataclasses.replace(car, gears=[reference, gear])
        out.append(handling.dsf_gearbox(one)[0][1])
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument(
        "work", type=Path, nargs="+", help="a build's work folder: its *.job.json name the cars and their games"
    )
    parser.add_argument("--cache", type=Path, default=REPO / "out" / "cache")
    args = parser.parse_args(argv)
    lines = TABLE.read_text(encoding="utf-8").splitlines()
    rows = {line.split("\t")[0]: i for i, line in enumerate(lines) if "\t" in line}
    count = 0
    for path in sorted(p for work in args.work for p in work.glob("*.job.json")):
        job = json.loads(path.read_text(encoding="utf-8"))
        media, game = job["media"], args.cache / job["game"].lower()
        # The game the car is converted from: two games can give a car different gears. A DLC database has the disc's cars too.
        databases = [*sorted(game.glob("dlc-*/gamedb.slt")), game / "gamedb.slt"]
        try:
            ratios = missing_ratios(
                handling.load_forza(media, databases), *built_gears(path.with_name(f"{media}.chnk"))
            )
        except (SystemExit, ValueError, TypeError, KeyError) as exc:
            print(f"{media}: {exc}")
            continue
        i = rows.get(media)
        kind = lines[i].split("\t")[1] if i is not None else "manual"
        if i is None and not ratios:
            continue
        text = "\t".join([media, kind, *(f"{r:.5f}" for r in ratios)])
        count += bool(ratios)
        if i is None:
            lines.append(text)
        else:
            lines[i] = text
    TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{count} cars with more than {handling.MAX_GEARS} gears")
    return 0


if __name__ == "__main__":
    sys.exit(main())
