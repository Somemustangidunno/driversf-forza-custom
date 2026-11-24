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

FAST_MPH = 190  # the felony rework's rule; the Lua file carries it too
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


def forza_speeds(build: Path) -> dict[str, float]:
    """{media: top speed in mph} of the cars of a build (work/*.json), where its handling was fitted to one."""
    out = {}
    for path in sorted((Path(build) / "work").glob("*.json")):
        if path.name.endswith((".fp.json", ".job.json")):
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        media = report.get("media")
        target = (((report.get("entry") or {}).get("handling") or {}).get("top_speed") or {}).get("target")
        if media and target:
            out[media] = round(float(target), 1)
    return out


def paint_counts(build: Path) -> dict[str, int]:
    """{media: how many paint colours its palette holds} of a build's cars: the colours a car can be repainted into."""
    out = {}
    for path in sorted((Path(build) / "work").glob("*.json")):
        if path.name.endswith((".fp.json", ".job.json")):
            continue
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        n = ((report.get("entry") or {}).get("paint") or {}).get("installed")
        if report.get("media") and isinstance(n, int):
            out[report["media"]] = n
    return out


def render(vanilla: dict[int, float], forza: dict[str, float], paints: dict[str, int] | None = None) -> str:
    lines = [
        "module(\"felony_rework\", package.seeall)",
        "-- written by `dsff topspeeds` (src/dsfforza/build/topspeeds.py): the top speed (mph) of every car, for the fast-car rule",
        f"FelonyRework_fastMph = {FAST_MPH}",
        "FelonyRework_topSpeedByModel = {",
    ]
    lines += [f"  [{mid}] = {mph}," for mid, mph in sorted(vanilla.items())]
    lines += ["}", "FelonyRework_topSpeedByMedia = {"]
    lines += [f'  ["{media}"] = {mph},' for media, mph in sorted(forza.items())]
    lines += ["}", "FelonyRework_paintCountByMedia = {"]  # the paint colours a ported car has (the repaint after a repair)
    lines += [f'  ["{media}"] = {n},' for media, n in sorted((paints or {}).items())]
    lines += ["}", ""]
    return "\n".join(lines)


def write(game: Path, build: Path, dsf: Path | None = None) -> Path:
    path = Path(game) / OUT
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render(vanilla_speeds(dsf), forza_speeds(build), paint_counts(build)), encoding="utf-8", newline="\r\n")
    return path


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--build", type=Path, required=True, help="a build folder with work/*.json")
    parser.add_argument("--game", type=Path, required=True, help="the game folder")
    parser.add_argument("--dsf", type=Path, help="the vanilla archive (default: the game's)")
    args = parser.parse_args(argv)
    path = write(args.game, args.build, args.dsf)
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
