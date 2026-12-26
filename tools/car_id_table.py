"""The table of car IDs for the mod menu's "Suspect by ID": `<game>/Common/UserLuaScripts/suspect_ids.txt`, one car per line, from the dsfcars car list
(packages.lua: the Forza cars, their police versions, the Super Snakes) and the base game's vehicle list (vehiclestats.lua).

    uv run python tools/car_id_table.py [--game "E:/Driver San Francisco"]
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def table(game: Path) -> list[str]:
    rows: dict[int, tuple[str, str]] = {}
    stats = read(game / "Common" / "LuaScripts" / "vehiclestats" / "vehiclestats.lua")
    for block in re.finditer(r"\[(\d+)\] = \{(.*?)\n  \}", stats, re.S):
        body = block.group(2)
        picture = re.search(r'Picture1 = "([^"]*)"', body)
        year = re.search(r'Year = "([^"]*)"', body)
        if picture:
            rows[int(block.group(1))] = (
                "base game",
                f"{picture.group(1).replace('_', ' ').upper()} ({year.group(1) if year else '?'})",
            )
    packages = read(game / "Common" / "UserLuaScripts" / "dsfcars" / "packages.lua")
    for m in re.finditer(r'\[(\d+)\] = \{ host = \d+, key = "([^"]+)", media = "[^"]*", name = "([^"]*)"', packages):
        key = m.group(2)
        kind = {"police": "police", "forza": "Forza"}.get(key.split(".")[0], "garage car")
        rows[int(m.group(1))] = (kind, m.group(3).upper())
    return [f"{i:4d}  {kind:<9} {name}" for i, (kind, name) in sorted(rows.items())]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--game", default="E:/Driver San Francisco")
    game = Path(ap.parse_args().game)
    lines = table(game)
    out = game / "Common" / "UserLuaScripts" / "suspect_ids.txt"
    out.write_text(
        "ID    kind      car (not every base game ID is a drivable car: the menu skips those)\r\n"
        + "\r\n".join(lines)
        + "\r\n",
        encoding="utf-8",
    )
    print(f"{len(lines)} cars written to {out}")


if __name__ == "__main__":
    main()
