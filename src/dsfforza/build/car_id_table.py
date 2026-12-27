"""The table of car IDs for the mod menu's "Suspect by ID": `<game>/Common/UserLuaScripts/suspect_ids.txt`, one car per line, from the dsfcars car list
(packages.lua: the Forza cars, their police versions, the Super Snakes) and the base game's vehicle list (vehiclestats.lua: a mod's loose one, else the game's packed one). Written by menupatch."""

from __future__ import annotations

import re
from pathlib import Path

from dsfforza.game import game_data

TABLE = Path("Common") / "UserLuaScripts" / "suspect_ids.txt"


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def table(game: Path) -> list[str]:
    rows: dict[int, tuple[str, str]] = {}
    loose = game / "Common" / "LuaScripts" / "vehiclestats" / "vehiclestats.lua"
    stats = read(loose) if loose.is_file() else game_data.vehiclestats_text(game / "media" / "ScriptsLuaScripts.fchunk")
    for block in re.finditer(r"\[(\d+)\] = \{(.*?)\n  \}", stats, re.S):
        body = block.group(2)
        picture = re.search(r'Picture1 = "([^"]*)"', body)
        year = re.search(r'Year = "([^"]*)"', body)
        if picture:
            rows[int(block.group(1))] = (
                "base game",
                f"{picture.group(1).replace('_', ' ').upper()} ({year.group(1) if year else '?'})",
            )
    added = game / "Common" / "UserLuaScripts" / "dsfcars" / "packages.lua"
    packages = read(added) if added.is_file() else ""
    for m in re.finditer(r'\[(\d+)\] = \{ host = \d+, key = "([^"]+)", media = "[^"]*", name = "([^"]*)"', packages):
        key = m.group(2)
        kind = {"police": "police", "forza": "Forza"}.get(key.split(".")[0], "garage car")
        rows[int(m.group(1))] = (kind, m.group(3).upper())
    return [f"{i:4d}  {kind:<9} {name}" for i, (kind, name) in sorted(rows.items())]


def write(game: Path) -> int:
    """The table beside the menu; how many cars it lists."""
    lines = table(game)
    head = "ID    kind      car (not every base game ID is a drivable car: the menu skips those)"
    (game / TABLE).write_bytes("".join(f"{line}\r\n" for line in (head, *lines)).encode("utf-8"))
    return len(lines)
