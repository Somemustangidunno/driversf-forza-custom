# Mod menu extras

Three diffs for WhiteSnoop's mod menu (`Common/UserLuaScripts/mo_mods.lua`), which is not ours and not in the release: a player gets it from its author.
Apply them by hand, in the order below; the installer does not. The menu's file has Windows line ends, the diffs may not: `patch` wants them alike.

`mo_mods.random-suspect.diff` (World Tools): **Random Suspect** (a random Forza civilian car) and **Suspect by ID** (steps through the drivable cars; the names are in `suspect_ids.txt`, made by `tools/car_id_table.py`). The spawner hands the car to the game's suspicious vehicle logic. Not tested in the game.

`mo_mods.shader-colours.diff`: the Set Shader/Color option of the spawn menu goes to 40 (it stopped at Color 8; the converted Forza cars have up to 33 paints, so black and the later colours could not be picked).

`mo_mods.staged-chase.diff`: **Chase: Copy of Current Car** stages one of the game's own chases ahead of you, a police car of its class after a copy of the car you drive; a pursuit starts when you shift into either (`FelonyRework_stageChase`, in the Felony Rework patches). Not tested in the game.
