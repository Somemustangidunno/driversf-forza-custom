"""The top speed of every car, for the felony rework's "fast car" rule (a car that can reach FAST_MPH or more is chased by
interceptors from felony level 1): `<game>/Common/UserLuaScripts/felonyrework/topspeeds.lua`.

    uv run dsff topspeeds --build out/build [--game <game folder>]

The base-game cars' speeds are what the handling simulator reaches with their VO3D (handling_sim.shown_top_speed, as the speedometer
shows it); a Forza car's is the top speed its handling was fitted to (work/<media>.json of a build, handling.top_speed.target).
The file maps base-game model IDs to mph and Forza media names to mph; the Lua looks a ported car up by its media name.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

FAST_MPH = 220  # the felony rework's rule; the Lua file carries it too
OUT = Path("Common") / "UserLuaScripts" / "felonyrework" / "topspeeds.lua"


def vanilla_speeds(dsf: Path | None = None) -> dict[int, float]:
    """{model ID: simulated top speed in mph} of the base game's cars."""
    from dsfforza.build import handling_dsf, handling_sim

    out = {}
    for mid, car in handling_dsf.load_fleet(dsf).items():
        try:
            out[int(mid)] = round(handling_sim.shown_top_speed(car["params"]), 1)
        except Exception:  # a vehicle without a usable VO3D (a trailer ...): no speed, the Lua falls back
            continue
    return out


def forza_speeds(build: Path, vanilla: dict[int, float] | None = None) -> dict[str, float]:
    """{media: top speed in mph} of the cars of a build (work/*.json), where its handling was fitted to one. A car whose handling
    could not be fitted (an electric car with no engine row) drives with its host car's handling: it gets the host's speed."""
    out = {}
    for path in sorted((Path(build) / "work").glob("*.json")):
        if path.name.endswith((".fp.json", ".job.json")):
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        media = report.get("media")
        fitted = ((report.get("entry") or {}).get("handling") or {}).get("top_speed") or {}
        if media and fitted.get("target"):  # what the car reaches where that is more than it was fitted to
            out[media] = round(
                max(
                    float(fitted[k])
                    for k in ("target", "before", "after")
                    if fitted.get(k) and (k != "before" or "after" not in fitted)
                ),
                1,
            )
        elif media and vanilla and report.get("ok") and report.get("host") in vanilla:
            out[media] = vanilla[report["host"]]
    from dsfforza.convert.variants import (
        VARIANTS,  # the Super Snakes are garage cars of their own media name (no work/ report under it)
    )

    for variant in VARIANTS.values():
        if variant.media_out:
            out[variant.media_out] = round(variant.top_speed, 1)
    out.update(CUSTOM_SPEEDS)
    from dsfforza.build.nfs_hp import CARS  # Hot Pursuit's cars: their handling is fitted to the speed of their Spec

    out.update({spec.media: float(spec.mph) for spec in CARS.values()})
    return out


# Cars made from DSF's own models (out/gallardo: no build report): their fitted top speeds (handling_sim.fit_top_speed)
CUSTOM_SPEEDS = {"LAM_GallardoLP5604_08": 207.5, "LAM_GallardoLP5502VB_09": 202.9}


def render(vanilla: dict[int, float], forza: dict[str, float]) -> str:
    lines = [
        'module("felony_rework", package.seeall)',
        "-- written by `dsff topspeeds` (src/dsfforza/build/topspeeds.py): the top speed (mph) of every car, for the fast-car rule",
        f"FelonyRework_fastMph = {FAST_MPH}",
        "FelonyRework_topSpeedByModel = {",
    ]
    lines += [f"  [{mid}] = {mph}," for mid, mph in sorted(vanilla.items())]
    lines += ["}", "FelonyRework_topSpeedByMedia = {"]
    lines += [f'  ["{media}"] = {mph},' for media, mph in sorted(forza.items())]
    lines += ["}", ""]
    return "\n".join(lines)


def write(game: Path, build: Path | list[Path], dsf: Path | None = None) -> Path:
    """`build`: a build folder, or several (the main build, the police and FM3 builds): a car the first one has keeps its speed."""
    path = Path(game) / OUT
    path.parent.mkdir(parents=True, exist_ok=True)
    vanilla = vanilla_speeds(dsf)
    forza: dict[str, float] = {}
    for one in build if isinstance(build, list) else [build]:
        for media, mph in forza_speeds(one, vanilla).items():
            forza.setdefault(media, mph)
    path.write_text(render(vanilla, forza), encoding="utf-8", newline="\r\n")
    return path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--build", type=Path, action="append", required=True, help="a build folder with work/*.json (repeatable)"
    )
    parser.add_argument("--game", type=Path, required=True, help="the game folder")
    parser.add_argument("--dsf", type=Path, help="the vanilla archive (default: the game's)")
    args = parser.parse_args(argv)
    path = write(args.game, args.build, args.dsf)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
