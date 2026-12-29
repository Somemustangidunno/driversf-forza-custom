# Mod menu extras

Additions to WhiteSnoop's mod menu (`Common/UserLuaScripts/mo_mods.lua`). The menu is not ours and not in the release: a player installs it first, then runs
`install.cmd --menu-extras` (or ticks it in the installer's menu). `--patches-only` adds them too when the menu is there. The installer keeps the menu's own
file in `dsfcars-backup/mod-menu`, and `--uninstall` puts it back. A menu that is another version, or edited by hand, is told and left alone
(`src/dsfforza/build/menupatch.py`).

- World Tools, **Day Changer**: the game's own moods in the order of a day, from clear day to dusk, fog and frozen; Default brings back the one the game had. There is no night in them.
- World Tools, **Traffic Jam**: the roads ahead fill up with slow traffic for a minute or so (needs the patched Felony Rework and our plugin).
- World Tools, **Random Suspect** (a random Forza civilian car) and **Suspect by ID** (steps through the drivable cars): the car is handed to the game's suspicious
  vehicle logic, hit it with your police car to start the chase. The installer writes the IDs and names to `suspect_ids.txt` beside the menu.
- World Tools, **Chase: Copy of Current Car**: a police car of its class after a copy of the car you drive, ahead of you; a pursuit starts when you shift into either.
- Spawn Car, **Set Shader/Color** goes to 40 (it stopped at Color 8; the converted cars have up to 33 paints).
- **RealismMod** needs `vedit/model_<id>.lua` for a car. The added cars have none, and it tried again every frame (the stats loaded again, a full garbage collection,
  thousands of log lines); now it tries once a car.

The suspect and chase options need the Felony Rework patches (`--felony-patches`). None of the World Tools options has been tested in the game.
