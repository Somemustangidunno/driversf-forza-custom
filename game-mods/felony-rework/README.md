# Felony Rework patches (SFPD edition)

Patches against the **Felony Rework** mod for Driver: San Francisco (a third-party mod: this repository does not contain
it). They give it the SFPD fork's pursuit system:

- police cars dealt by felony level out of a **unified pool**: patrol cars and Forza regular cars at levels 1 to 4,
  the interceptor class (Forza interceptors, the Corvette, the SWAT truck) from level 5, and from level 1 against a
  player car whose speed stat is above the fastest regular police car's (`FelonyRework_fastCarInterceptors`);
- police cars that are **resident** in the chapter's mission pot (`tools/game/lua/dsfcars/register.lua`, `POLICE_POT`),
  so a pursuit never loads a model;
- regular cars that fall behind are **dismissed** (they stop chasing and drive off; `FelonyRework_dismissRegulars`);
- roadblock cars get a **cop driver**; the pursuit's traffic is thinned for the police cars' slots;
- the `[Scanner]` and census lines in `Driver.log` that [driversf-felony-scanner](https://github.com/Somemustangidunno/driversf-felony-scanner) reads.

## Apply

**With the installer:** `install.cmd --police --felony-patches`. It applies the patches to your Felony Rework (no git
needed), after copying each file to `dsfcars-backup\felony-patches\`; `install.cmd --uninstall` puts them back. It
patches each file from the original (that backup, or the file with the patch taken off it), so a file an older release's
patches changed gets the new ones, and it makes the backup when the game was patched by hand. It stops, changing nothing,
if Felony Rework is missing or a file is neither the original release nor patched with these patches and has no backup
(edited by hand). The cars' `bootstrap.lua` opens the mod menu (`mo.lua`) and Felony Rework (`felonyrework.lua`) when
no other bootstrap does, so the patched mod runs even when its own bootstrap was not installed.
The original mods are **required** and are not part of this repository: Driver: San Francisco 1.04, an ASI loader,
DriverNGHook (the installer fetches or takes `--hook-archive`) and the Felony Rework release. By hand:

1. Install Driver: San Francisco 1.04, DriverNGHook and the Felony Rework release (its own readme), then this
   fork's cars (`install.cmd --police`).
2. Back up the files below.
3. From the game folder (the one with `Driver.exe`), with [git](https://git-scm.com/) installed:

   ```
   for %f in (<path to this folder>\patches\*.patch) do git apply --ignore-whitespace --whitespace=nowarn -p1 "%f"
   ```

   (or `patch -p1 -l < file` with GNU patch). The patches are for the unmodified release; a mod folder that was already
   changed by hand may need the hunks applied by hand.

| Patch | File |
|---|---|
| `UserLuaScripts__felonyrework__felonybackupmanager.lua.patch` | the pools, dismissal, fast-car rule, scanner lines |
| `UserLuaScripts__felonyrework__crimewatch.lua.patch` | after an escape the damaged car is a reported vehicle until it is repaired ("Repair your car to fully escape!") |
| `UserLuaScripts__felonyrework__patrolmanager.lua.patch` | more patrol cars in free roam, at least two while the player is looked for |
| (`topspeeds.lua`, written by `dsff topspeeds` / the installer) | the top speed of every car: the fast-car rule is a car that reaches 220 mph (the state units: 190 mph) |
| `UserLuaScripts__felonyrework__roadblocks.lua.patch` | cop drivers in roadblock cars |
| `UserLuaScripts__felonyrework__felonymusic.lua.patch` | the in-game pursuit music rotation |
| `UserLuaScripts__felonyrework.lua.patch` | the optional dynamic-chatter hook, HUD values |
| `LuaScripts__gamelogic__felony__data__felonygetawaydata.lua.patch` | out of sight for 20 s (was 30) to escape when you are the suspect |
| `LuaScripts__gamelogic__felony__data__felonychasedata.lua.patch` | out of sight for 15 s (was 25) for the AI suspects when you are the cop |
| `LuaScripts__gamelogic__felony__felony_patrollingvehiclemanager.lua.patch` | a Forza police car on patrol gets its cop driver |
| `LuaScripts__gamelogic__felony__felony_getaway.lua.patch` | extra log lines (the game's own script, patched) |

Settings are the `FelonyRework_*` variables at the top of `felonybackupmanager.lua` (the pool sizes, the dismissal
switches, `FelonyRework_dismissDespawn = false`: destroying dismissed cops crashed the game).

## Notes

- **Playing as a cop is a work in progress**: the pools and the scanner lines are built for the player as the suspect; cop mode (the scanner's cop chatter and music, takeovers, the mod menu's suspect spawner) is only lightly tested. See `research/cop-mode.md`.

- `dsfcars.ini` needs `vehicle_slots` of 45 or more for the resident pot (`police cars resident in the mission pot` in
  `Driver.log`); more cars in the pot than slots hangs the loading screen.
- This is tested by playing it, not by an automated test; read `Driver.log`.
