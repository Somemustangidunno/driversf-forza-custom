"""Patch logs: the cars each update changed, so an update builds those and checks no other car.

tools/batches/patchlogs/<NNN>-<name>.json, one per update, in order:

    {"patch": 2, "title": "...", "cars": ["mcl_f1_93", ...], "notes": "..."}

`cars` are the media names (lower case) the update's changes reach and that have to be built again; a car
the last build lacks (a new one) is built anyway. A finished build records the patch level of the code that
built it (patch-level.json in the build folder: the highest patch log then present). `dsff install
--update-cars` with no names builds the cars of every log above the build's level, so a build made before
the first update (no record) gets all of them and one made after the first only the later ones;
`--since-patch N` says which level an unrecorded build is at.
"""

from __future__ import annotations

import json
from pathlib import Path

from dsfforza import REPO

DIR = REPO / "tools" / "batches" / "patchlogs"
STAMP = "patch-level.json"


def logs(folder: Path = DIR) -> list[dict]:
    """The patch logs, in patch order (none when the folder is missing)."""
    out = []
    for path in sorted(folder.glob("*.json")) if folder.is_dir() else []:
        try:
            log = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if isinstance(log, dict) and isinstance(log.get("patch"), int):
            out.append(log)
    return sorted(out, key=lambda log: log["patch"])


def latest(folder: Path = DIR) -> int:
    """The patch level of this code: the highest patch log (0: none)."""
    return max((log["patch"] for log in logs(folder)), default=0)


def cars_since(level: int, folder: Path = DIR) -> list[str]:
    """The cars of every patch log above `level`, sorted."""
    return sorted({str(c).lower() for log in logs(folder) if log["patch"] > level for c in log.get("cars", [])})


def cars_of(patches, folder: Path = DIR) -> list[str]:
    """The cars of exactly these patch logs, sorted."""
    return sorted({str(c).lower() for log in logs(folder) if log["patch"] in set(patches) for c in log.get("cars", [])})


def police_of(patches=None, since: int = 0, folder: Path = DIR) -> list[str]:
    """The police cars (`police` of the logs) of exactly these patch logs, else of every log above `since`, sorted."""
    want = (lambda n: n in set(patches)) if patches else (lambda n: n > since)
    return sorted({str(c).lower() for log in logs(folder) if want(log["patch"]) for c in log.get("police", [])})


def level_after(level: int, applied, folder: Path = DIR) -> int:
    """The patch level of a build at `level` once the logs `applied` are in it: the logs above the level in order,
    as far as every one of them is applied (a gap stops it: the build still lacks that log's cars)."""
    for log in logs(folder):
        if log["patch"] <= level:
            continue
        if log["patch"] not in set(applied):
            break
        level = log["patch"]
    return level


def read_level(build: Path) -> int | None:
    """The patch level a finished build was made at (None: it has no record)."""
    try:
        return int(json.loads((Path(build) / STAMP).read_text(encoding="utf-8"))["patch"])
    except (OSError, ValueError, KeyError, TypeError):
        return None


def write_level(build: Path, level: int) -> None:
    if not Path(build).is_dir():  # (no build was made there: nothing to stamp)
        return
    (Path(build) / STAMP).write_text(json.dumps({"patch": level}) + "\n", encoding="utf-8", newline="\n")
