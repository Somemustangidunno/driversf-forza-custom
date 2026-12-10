# driversf-forza-custom (the SFPD edition of driversf-forza)

A fork of [xob0t/driversf-forza](https://github.com/xob0t/driversf-forza) (v0.3.1) that adds the cars from your
own Forza Horizon and Forza Motorsport 4 discs to Driver: San Francisco on PC, and goes further on the police side:
**77 SFPD police cars** built from those cars, a felony system that deals them out by felony level (with a reworked
economy, takeovers and chase tactics), two Super Snake garage cars, an optional speed uncap for `Driver.exe`, and the
car-building changes that came with them. It is a fork in its own right: it installs and builds by itself, no
updater and no patch over the upstream release.

The cars are built on your PC from your discs. This project ships no game, no Forza and no third-party audio files.

## What the fork adds

**SFPD police cars** (`install.cmd --police`; the list is `tools/batches/police.txt`)
- 77 police versions of the ported cars in the game's own black and white: grey door and roof panels, the star badge,
  the roof lightbar and a push bar on the common patrol cars. 10 are everyday patrol cars, 28 sports cars, 39
  interceptors; each pool has an SUV or two (Explorer, X5 M, Q7, Raptor, Cayenne).
- Per-class stat buffs so the units keep up with the cars they chase: a torque and top-speed lift per class (regular,
  SUV, interceptor SUV, open-top, interceptor) with a floor for the slow cars, which keeps the order inside a class (an M3
  GTS still stays under an F430 Scuderia). The governor, mass and grip get the fork's earlier small boost as well.
- The door and roof panels, and the racing stripes of other cars, are drawn on the game's shared paint material, so
  they scratch and dent like the paint itself.
- A livery editor (`tools/livery_editor.py`) and per-car tweaks (`tools/batches/police-livery.json`).

**Garage cars** (`install.cmd --super-snakes`): the Shelby GT500 Super Snake and Jack Rourke's Super Snake, built from
the GT500 with their own badges, side stripes, engines and top speeds.

**Felony system** (`game-mods/felony-rework/`, patches for the Felony Rework mod, not the mod itself)
- Police cars are dealt by felony level out of one pool: patrol cars and Forza regular cars at levels 1 to 4, the
  interceptor class (Forza interceptors, the Corvette, the SWAT truck) from level 5, or from level 1 against a player
  car the regular cars cannot keep up with.
- The police cars are **resident** in the chapter's mission pot (a different set each session, at least one SUV of each
  pool, or a list of your own in `dsfcars\police_pot.lua`), so no model is loaded in the middle of a pursuit.
- Chasers alternate attack waves and a follow phase; the waves get longer and the follow distance shorter with the
  felony level (30 s at level 2 to 120 s at level 6).
- Speed takeovers: state units come for a car that reaches 190 mph, the feds at 220 mph, with delays that count from the
  start of the level and a wait of a minute before Cross can arrive. A speed takeover pays between the two levels.
- A reworked economy: fines capped at 10,000 (reached at 10 million willpower), a pursuit pays five times as much, a bust
  takes more, and an escape pays in two parts (half when you lose the cops, the rest when you repair the car, with the
  willpower in the game's own willpower box).
- Roadblock cars get cop drivers; regular cars that fall behind are dismissed; the log carries the lines the companion
  police-scanner reads (see below). The files are in `game-mods/felony-rework/` (`patches/` is applied by
  `install.cmd --police --felony-patches` and holds all of it; `economy/README.md` lists the numbers).
- Playing as a cop is **still a work in progress**: the chatter and the state / fed takeovers are not done for it
  (`research/cop-mode.md`).

**Speed uncap** (`install.cmd --uncap-speed`, close the game first)
- Patches `Driver.exe` (a copy is kept; `--uninstall` puts it back). It lifts two engine limits: the player's **boost**,
  which stopped at 207 mph on the speedometer, and the speed of **every AI car in a pursuit, the NPC traffic as well as the
  cops**, which was held at 157 mph (world) whatever the car's own top speed. Both now stop at 300 mph (world), about
  387 on the speedometer. It is an edit of the exe, not a plugin: a reinstall or an update of the game's files removes
  it, and the installer applies it again with the option. (`src/dsfforza/build/speedpatch.py`.)
- The units may spin out in corners at these speeds: the AI does not slow for them.

**Other game mods in `game-mods/`**: mod-menu extras (a random Forza suspect, a suspect by car ID with a table of the IDs,
a Moods Rework weather switch), a retry fix for RealismMod, and the crash guard below.

**Car building**
- Top speed fitted to Forza's (`handling_sim.fit_top_speed`), more grip for race cars, rear windows that stay on the
  body, active spoilers on hosts that have one, sharper stripe and decal edges and HUD badges, engine-sound fixes with a
  per-car loudness table, hand-placed number plates, race liveries and racing stripes, Forza Horizon 2 cars.
- The full list, patch by patch: [CHANGELOG.md](CHANGELOG.md) and `tools/batches/patchlogs/` (patch 13 is the latest).

**Crash guard** (`game-mods/replay-guard/`): a small plugin that stops seven null-pointer crashes of `Driver.exe` 1.04
found while testing. Installed by `install.cmd` by default (`--no-crash-guard` skips it).

**Police scanner** (a separate project): [driversf-felonyscanner](https://github.com/Somemustangidunno/driversf-felonyscanner) reads `Driver.log`
and plays the dispatch chatter and the pursuit music. Its pursuit lines come from the `[Scanner]` log lines these patches
write.

Most of this was tested by playing, not by an automated test; the speed uncap, the chaser speed assist and the newest
patches are the least tested. Credits and what is not included: [NOTICE.md](NOTICE.md).

---

# driversf-forza (upstream README)

Adds the cars from your own Forza Horizon and Forza Motorsport 4 discs (Xbox 360)
to Driver: San Francisco on PC. The cars are built on your PC from your discs; this
project ships no game or Forza files.

## What you need

- Windows 10 or 11.
- Driver: San Francisco for PC, version 1.04, with its original game files.
- Your Forza disc images (`.iso`, any file names): Forza Horizon, and Forza
  Motorsport 4 discs 1 and 2. A car that is only on a disc you don't have is skipped.
  Forza Horizon 2 and Forza Motorsport 4's downloadable car packs aren't used yet
  ([#162](https://github.com/xob0t/driversf-forza/issues/162)).
- The Microsoft Visual C++ 2015-2022 Redistributable, **x86**
  (<https://aka.ms/vs/17/release/vc_redist.x86.exe>). The installer checks for it.
- About 22 GB of free disk space (the installer checks it before it starts). The
  first build takes one to a few hours, depending on the PC; it runs at low
  priority, so the PC stays usable.

## Install

1. Download the latest `driversf-forza-<version>.zip` from this
   repository's Releases and unzip it.
2. Put your Forza `.iso` files in its `assets` folder.
3. Close the game and double-click `install.cmd`. Windows may say it can't
   verify the publisher (the zip came from the internet): click **Run**. To
   skip that warning, right-click the zip before unzipping it, choose
   **Properties** and tick **Unblock**.

The first time, it asks for your game folder (the one with `Driver.exe`) and
remembers it. It installs [uv](https://docs.astral.sh/uv/) if you don't have it,
builds every car, backs up your save, and installs each car as a file of its own
beside the game's files: no game file is replaced. Run it again after an update:
only what changed is rebuilt. Over an install of version 0.1.8 or earlier, which
replaced game files, it puts those files back and moves the cars to the new
layout; every car keeps its ID, and with it its unlocked and owned flags in your
save.

## Uninstall

In a terminal in the unzipped folder, `.\install.cmd --uninstall` removes the cars and
everything the installer added.

What the installer changes, your save game, and the known limits:
[INSTALL.md](INSTALL.md).

## Reporting a bug

Reporting a bug: run `.\install.cmd --report` and attach the zip, with a
screenshot and the car's name ([what is in it](INSTALL.md#reporting-a-bug)).

## Acknowledgements

- [DriverNGToolkit](https://github.com/xob0t/DriverNGToolkit)
  (SoapyMan, ReHamster; fork carrying fixes until upstream resolves
  [ReHamster/DriverNGToolkit#2](https://github.com/ReHamster/DriverNGToolkit/issues/2),
  [#3](https://github.com/ReHamster/DriverNGToolkit/issues/3) and
  [#4](https://github.com/ReHamster/DriverNGToolkit/issues/4)):
  DriverNGHook, which runs the registration Lua.
- [Driver-SF-Traffic-Extension](https://github.com/F3nd3rB3nd3r/Driver-SF-Traffic-Extension)
  (F3nd3rB3nd3r): research into vehicle-provider maps, the model-audio registry
  and traffic streaming limits, used to correct the optional vehicle-slot raise.
- [driver-tools](https://github.com/Fireboyd78/driver-tools) (Fireboyd78):
  Driver chunk, model and hierarchy formats.
- [carbin-garage](https://github.com/ItsNotPaths/carbin-garage) (ItsNotPaths):
  the Forza carbin format description.
- [ForzaTech-extraction-tools](https://github.com/Doliman100/ForzaTech-extraction-tools)
  (Doliman100): Forza string table and data layouts.
- [Ultimate ASI Loader](https://github.com/ThirteenAG/Ultimate-ASI-Loader) (ThirteenAG).
- [vgmstream](https://github.com/vgmstream/vgmstream): decoding Forza's XMA engine audio.
- [unluac](https://sourceforge.net/projects/unluac/): decompiling the game's Lua.
- [Ghidra](https://github.com/NationalSecurityAgency/ghidra) and
  [Capstone](https://github.com/capstone-engine/capstone): reverse engineering `Driver.exe`.
- Reflections and Ubisoft for Driver: San Francisco; Turn 10 and Playground
  Games for Forza Motorsport 4 and Forza Horizon.

## License

[MIT](LICENSE). The game files and Forza assets are not covered and are not
included.

Developers: see `research/` for the notes and `CHANGELOG.md` for the history.
