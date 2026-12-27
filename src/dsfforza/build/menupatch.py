"""Our additions to WhiteSnoop's mod menu (game-mods/mod-menu-extras): suspects to chase, a staged chase, every paint of a car in Spawn Car, and
RealismMod left alone on cars it has no handling file for. The menu is a third-party mod this repository does not contain: the game must have it.
Patched and put back as Felony Rework is (felonypatch).

    uv run dsff install --menu-extras     # through the installer
"""

from __future__ import annotations

from pathlib import Path

from dsfforza.build import car_id_table, felonypatch

MENU = felonypatch.Mod(
    "WhiteSnoop's mod menu",
    "--menu-extras",
    Path(__file__).resolve().parents[3] / "game-mods" / "mod-menu-extras" / "patches",
    Path("dsfcars-backup") / "mod-menu",
    Path("Common") / "UserLuaScripts" / "mo_mods.lua",
)


def installed(game: Path) -> bool:
    return (game / MENU.marker).is_file()


def problems(game: Path) -> list[str]:
    return felonypatch.problems(game, MENU)


def apply(game: Path) -> list[str]:
    """The files changed; the list of car IDs beside the menu is written anew each time (the cars may be others)."""
    changed = felonypatch.apply(game, MENU)
    car_id_table.write(game)
    return changed


def restore(game: Path) -> list[str]:
    restored = felonypatch.restore(game, MENU)
    if restored:
        (game / car_id_table.TABLE).unlink(missing_ok=True)
    return restored
