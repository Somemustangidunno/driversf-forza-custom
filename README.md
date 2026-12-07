# driversf-forza, SFPD edition

A fork of [xob0t/driversf-forza](https://github.com/xob0t/driversf-forza) (v0.3.0) that adds the cars from your
own Forza Horizon and Forza Motorsport 4 discs to Driver: San Francisco on PC, and goes further on the police side:
**51 SFPD police cars** built from those cars, a felony system that deals them out by felony level, and the
car-building changes that came with them. It is a fork in its own right: it installs and builds by itself, no
updater and no patch over the upstream release.

The cars are built on your PC from your discs. This project ships no game, no Forza and no third-party audio files.

## What the fork adds

**SFPD police cars** (`install.cmd --police`; the list is `tools/batches/police.txt`)
- Fifty-one police versions of the ported cars, in the game's own black and white: grey door and roof panels, the star
  badge, the roof lightbar and a push bar on the common patrol cars.
- The door and roof panels, and the racing stripes of other cars, are drawn on the game's shared paint material, so they
  scratch and dent like the paint itself.
- A small stat boost for police cars (speed, acceleration, a little more crash strength).
- A livery editor (`tools/livery_editor.py`) and per-car tweaks (`tools/batches/police-livery.json`).

**Felony system** (`game-mods/felony-rework/`, for the Felony Rework mod; patches, not the mod)
- Police cars deal by felony level: patrol cars and Forza regular cars at levels 1 to 4, interceptors, the Corvette and
  the SWAT truck from level 5, or from level 1 against a player car the regular cars cannot keep up with.
- The police cars stay loaded in the chapter's mission pot, so no model is loaded in the middle of a pursuit.
- Regular cars that fall behind are dismissed, roadblock cars get cop drivers, and the log carries the lines the
  companion [dsf-scanner](https://github.com/) (police-scanner chatter and pursuit music) reads.

**Car building**
- Top speed fitted to Forza's (`handling_sim.fit_top_speed`), more grip for race cars, rear windows that stay on the
  body, active spoilers on hosts that have one, sharper stripe and decal edges, an opaque sun banner on the Ferrari
  F430 GT and the McLaren F1 GTR.
- Race liveries and racing stripes, hand-placed number plates, Forza Horizon 2 cars, engine-sound fixes.
- The full list, patch by patch: [CHANGELOG.md](CHANGELOG.md) and `tools/batches/patchlogs/`.

**Crash guard** (`tools/replayguard/`): a small plugin that stops three null-pointer crashes of `Driver.exe` 1.04 found
while testing.

Credits and what is not included: [NOTICE.md](NOTICE.md).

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

Developers: see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
