"""The performance index and class of every car, for the garage cards (tools/batches/car-ratings.tsv, drawn by build/card_rating.py).

One scale for all cars, Forza Motorsport 4's (its class letters and colours too): a car FM4 has, with its DLC, shows FM4's own
number; a car of another game that game's number carried over by the cars both have (a cubic through 156 to 418 of them, 16 to 20
points off on average); a car no Forza game has, one worked out from its figures (CUSTOM, `from_figures`).

    python tools/car_ratings.py                              write the table (needs the extracted gamedbs in out/cache)
    python tools/car_ratings.py --figures KW KG MPH SECONDS  the number for a car of these figures (top speed, 0-60 mph)
"""

from __future__ import annotations

import argparse
import math
import sqlite3
import sys
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[1]
CACHE = REPO / "out" / "cache"
TABLE = REPO / "tools" / "batches" / "car-ratings.tsv"
sys.path.insert(0, str(REPO / "src"))

# Cars no Forza game has: (the FM4 car they are measured from, its figures, theirs), each (kW, kg, top speed mph, 0-60 mph s).
# The difference the formula sees is added to the base car's own number, so the formula's miss on that car cancels.
CUSTOM = {
    "LAM_GallardoLP5604_08": ("LAM_GallardoLP570_11", (419, 1340, 202, 3.2), (412, 1410, 202, 3.5)),
    "LAM_GallardoLP5502VB_09": ("LAM_GallardoLP570_11", (419, 1340, 202, 3.2), (405, 1380, 199, 3.7)),
}


def display(classes: list[tuple[float, int]], raw: float) -> float:
    """The number the game shows for Data_Car.PerformanceIndex: linear between the classes' upper ends (CarClasses)."""
    low, shown = 0.0, 100.0
    for top, top_shown in classes:
        if raw <= top:
            return shown + (raw - low) / (top - low) * (top_shown - shown)
        low, shown = top, top_shown
    return shown


def load(game: str) -> dict[str, dict]:
    """{media, lower case: its Data_Car row and `pi`} of a game with its DLC."""
    out = {}
    folder = CACHE / game
    for path in [folder / "gamedb.slt", *sorted(folder.glob("dlc-*/gamedb.slt"))]:
        if not path.is_file():
            continue
        db = sqlite3.connect(path)
        db.row_factory = sqlite3.Row
        classes = db.execute(
            "SELECT MaxPerformanceIndex, MaxDisplayPerformanceIndex FROM CarClasses ORDER BY Id"
        ).fetchall()
        for row in db.execute(
            "SELECT * FROM Data_Car WHERE PerformanceIndex > 0 OR (PerformanceIndex = 0 AND SimPeakPower > 0)"
        ):
            car = dict(row) | {"pi": display([tuple(c) for c in classes], row["PerformanceIndex"])}
            out[row["MediaName"].lower()] = car
        db.close()
    return out


def _features(kw: float, kg: float, mph: float, seconds: float) -> list[float]:
    a = [math.log(kw / kg), math.log(kw), math.log(mph), math.log(seconds)]
    return [1.0, *a, *(a[i] * a[j] for i in range(4) for j in range(i, 4))]


def _figures(car: dict) -> tuple[float, float, float, float] | None:
    values = (
        car["SimPeakPower"] / 10 if car["SimPeakPower"] else 0,
        (car["CurbWeight"] or 0) * 100,
        car["TopSpeed-mph"] or 0,
        car["Time:0-60-sec"] or 0,
    )
    return values if all(v > 0 for v in values) else None


def formula(fm4: dict[str, dict]) -> tuple[np.ndarray, float]:
    """(the coefficients of _features fitted to FM4's cars, its mean miss on cars left out of the fit)."""
    pairs = [(f, car["pi"]) for car in fm4.values() if (f := _figures(car))]
    x, y = np.array([_features(*f) for f, _ in pairs]), np.array([pi for _, pi in pairs])
    order = np.random.default_rng(0).permutation(len(y))
    miss = np.zeros(len(y))
    for held in np.array_split(order, 10):
        rest = np.setdiff1d(order, held)
        miss[held] = x[held] @ np.linalg.lstsq(x[rest], y[rest], rcond=None)[0] - y[held]
    return np.linalg.lstsq(x, y, rcond=None)[0], float(np.abs(miss).mean())


def from_figures(fit: np.ndarray, kw: float, kg: float, mph: float, seconds: float) -> float:
    return float(np.dot(_features(kw, kg, mph, seconds), fit))


def carry_over(game: dict[str, dict], fm4: dict[str, dict]) -> np.ndarray:
    """The cubic from a game's numbers to FM4's, through the cars both have."""
    common = [m for m in game if m in fm4]
    return np.polyfit([game[m]["pi"] for m in common], [fm4[m]["pi"] for m in common], 3)


def ratings() -> tuple[dict[str, tuple[int, str]], np.ndarray, float]:
    """({media: (number, where it is from)}, the formula, its miss)."""
    fm4 = load("fm4")
    fit, miss = formula(fm4)
    out = {car["MediaName"]: (car["pi"], "fm4") for car in fm4.values()}
    known = set(fm4)
    for name in ("fh1", "fh2", "fm3"):
        game = load(name)
        cubic = carry_over(game, fm4)
        for media, car in game.items():
            if media not in known:
                known.add(media)
                out[car["MediaName"]] = (np.polyval(cubic, car["pi"]), name)
    for media, (base, its, own) in CUSTOM.items():
        out[media] = (fm4[base.lower()]["pi"] + from_figures(fit, *own) - from_figures(fit, *its), "figures")
    from dsfforza.build.nfs_hp import CARS

    for (
        spec
    ) in CARS.values():  # Hot Pursuit's cars, from the Forza car their figures come from; 0-60 mph by weight and power
        if spec.media in CUSTOM:
            continue
        base = fm4[spec.base.lower()]
        kw, kg, mph, seconds = _figures(base)
        # its top speed from the base car's, by the power (drag grows with its cube): Forza's figures and Hot Pursuit's do not compare
        own = (spec.kw, spec.kg, mph * (spec.kw / kw) ** (1 / 3), seconds * ((spec.kg / spec.kw) / (kg / kw)) ** 0.6)
        out[spec.media] = (base["pi"] + from_figures(fit, *own) - from_figures(fit, kw, kg, mph, seconds), "figures")
    from dsfforza.convert import variants

    for v in variants.VARIANTS.values():  # tuned versions of a Forza car: more torque and weight, another top speed
        car = fm4.get(v.media.lower())
        f = _figures(car) if car else None
        if f:
            kw, kg, mph, seconds = f
            tuned = (
                kw * v.torque,
                kg + v.extra_kg,
                v.top_speed or mph,
                seconds * (1 + v.extra_kg / kg) / v.torque**0.5,
            )
            out[v.media_out] = (car["pi"] + from_figures(fit, *tuned) - from_figures(fit, *f), "figures")
    return {m: (min(max(round(pi), 100), 999), source) for m, (pi, source) in out.items()}, fit, miss


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--figures", nargs=4, type=float, metavar=("KW", "KG", "MPH", "SECONDS"))
    args = parser.parse_args(argv)
    table, fit, miss = ratings()
    if args.figures:
        print(f"{from_figures(fit, *args.figures):.0f} (give or take {miss:.0f})")
        return 0
    lines = [
        "# Written by tools/car_ratings.py: media, performance index on FM4's scale, where it is from.",
        *(f"{m}\t{pi}\t{source}" for m, (pi, source) in sorted(table.items(), key=lambda kv: kv[0].lower())),
    ]
    TABLE.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print(f"{len(table)} cars; the formula misses FM4's own numbers by {miss:.0f} on average")
    return 0


if __name__ == "__main__":
    sys.exit(main())
