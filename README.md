# driversf-forza-custom [mustang's random assortment of bug fixes and new features]

A fork of [xob0t/driversf-forza](https://github.com/xob0t/driversf-forza) (v1.0.2) that adds the cars from Forza Horizon, Forza Horizon 2, Forza Motorsport 3 and Forza Motorsport 4 discs to Driver: San Francisco on PC, additionally supports FH1 DLC
also adds **196 new police cars!!!!!**, wow isn't that cool?! they're all built from the forza cars if selected in the installer

!!! note: pls dont create a new game after installing, game won't load

primarily AI made

## What the fork adds

**SFPD police cars** (`install.cmd --police`; the list is `tools/batches/police.txt`)
- 196 police versions of the ported cars in a lore friendly livery
- Classified in 3 categories: [71] traffic, [62] sports, [63] interceptor
- Performance boost for the police vehicles
- Felony level based cars [traffic at 1-4, sports 3-4, interceptor 5-6]
- Spike Strips for roadblocks, and EMP's for units

**Custom cars**
- `install.cmd --super-snakes`: the Shelby GT500 Super Snake and Jack Rourke's Super Snake, built from the 2010 GT500 with updated performance, badging and liveries.
- `install.cmd --gallardos`: the Gallardo LP 560-4 and LP 550-2 Valentino Balboni, made from the game's own Gallardo with their own handling (needs the Forza Horizon disc).

**Forza Motorsport 3 cars** (`install.cmd --fm3-ultimate`): 86 cars the other games don't have, race liveries included. Needs both discs of the Ultimate Collection.

**Felony patches** (`game-mods/felony-rework/`, patches for the Felony Rework mod, not the mod itself)
- The police cars are **resident** in the chapter's mission pot (a different set each session), if you want a custom pool you can use dsfcars\police_pot.lua
- More aggressive police behavior, scales with felony level
- Takeovers go by your car's top speed: state units from 190 mph (felony 3) and 205 mph (felony 4), federal units from 220 mph (felony 5) and 250 mph (felony 6)
- All new police vehicles are driveable by the player
- Tweaked willpower values: fines capped at 10,000 (reached at 10 million willpower), a pursuit pays five times as much, a bust
  takes more, and an escape pays in two parts (half when you lose the cops, the rest when you repair the car).
- Playing as a cop is **still a work in progress**
  (`research/cop-mode.md`).
  
**Police scanner & Music** : [driversf-felony-scanner](https://github.com/Somemustangidunno/driversf-felony-scanner) 
Submod of this, reads `Driver.log` and plays chatter and pursuit music. Its pursuit lines come from the `[Scanner]` log lines these patches
write.
You can also get the custom EMP sounds here.
More info on it's repo.

**Speed uncap** (`install.cmd --uncap-speed`)
- Patches `Driver.exe` (a copy is kept; `--uninstall` puts it back). It lifts two engine limits: the player's **boost**,
  which stopped at 207 mph on the speedometer, and the speed of **every AI car in a pursuit, the NPC traffic as well as the
  cops**, which was held at 157 mph (world) whatever the car's own top speed. Both now stop at 300 mph (world), about
  387 on the speedometer. It is an edit of the exe, not a plugin: a reinstall or an update of the game's files removes
  it, and the installer applies it again with the option. (`src/dsfforza/build/speedpatch.py`.)
- The units may spin out in corners at these speeds: the units don't get pathfinding changes

**Car building**
- Accurate (hopefully) topspeeds for the cars, especially those above 207 MPH [note that ingame speed is different from speedo speed, only accurate on speedo]
- Support For Forza Horizon 1 DLC, and Forza Horizon 2 [Xbox 360 .iso]
- Race cars and vehicles with other kinds of decals [stripes etc] actually get them now, they may look a bit choppy sometimes but they should work [uses upstream version for v1.1.0 onwards] 
- License plate positions manually checked for each car, should be way more accurate now.
- The full list, patch by patch: [CHANGELOG.md](CHANGELOG.md) and `tools/batches/patchlogs/`

**Wheel support**
- Supports the Logitech G29 SE by default.
- Adds Shifter support [paddle + H-Pattern, used based on transmission type]
- Adds Clutch support
- Physical handbrake support is untested, wheels have toggle handbrake behavior instead of hold.


If you want your own wheel supported, run wheel-setup.cmd. If the wheel still isn't supported make a issue.

other stuff:
has various crash guards for the replay editor since it hates my changes, may or may not the replays
don't run the installer while the game is open, it won't like that

Credits and what is not included: [NOTICE.md](NOTICE.md).

Playtested extensively in freeroam, but not in missions. Some issues may come from the main mod itself rather than the fork.

# driversf-forza (upstream README, adjusted to this fork)

Adds the cars from your own Forza Horizon and Forza Motorsport 4 discs (Xbox 360)
to Driver: San Francisco on PC. The cars are built on your PC from your discs; this
project ships no game or Forza files.

## What you need

- Windows 10 or 11.
- Driver: San Francisco for PC, version 1.04, with its original game files.
- Your Forza disc images (`.iso`, any file names): Forza Horizon, and Forza
  Motorsport 4 discs 1 and 2, plus any downloaded FM4 car packs (Xbox 360 LIVE
  packages; [details](INSTALL.md#forza-motorsport-4-dlc-packages)). A car that
  is only on a disc you don't have is skipped. This fork also reads Forza Horizon 2
  (Xbox 360) and the two Forza Motorsport 3 Ultimate Collection discs.
- For a fresh 721-car desktop build and install, allow about 34 GiB of free
  space across the build and game drives (~2.5 GiB installed with default
  lossless car compression; ~13 GiB with `--car-compression off`). The
  installer checks both drives before it starts. The first full build takes one
  to a few hours at low priority. Picking individual cars in the Web Builder
  only uses space for the cars you install.

## Install

Use the desktop installer (option 2) for this fork: the Web Builder is upstream's page. It builds
upstream's cars only, without the police cars, the custom cars, the FM3 cars or the Felony Rework patches.

### Option 1: Web Builder (upstream's cars only)

Open the **[Web Builder](https://xob0t.github.io/driversf-forza/)** — everything
runs locally in your browser with WebAssembly, and your files never leave your PC.

1. Close the game. Optionally place your Forza `.iso` and DLC files in
   `<game>\dsfcars\sources\` (or add them from another folder or drive inside
   the page).
2. Click **Open Driver: San Francisco Folder** and select the folder containing
   `Driver.exe` (Chrome, Edge, or Brave install directly; Firefox and Safari
   download a ZIP to extract into the game folder).
3. Complete the one-time **Runtime setup** prompt: download `dinput8.dll`
   (Ultimate ASI Loader) and `dsfcars.asi` into your game folder, then click
   **Install Lua & INI**.
4. Pick the cars you want (or update already-installed cars) and click **Build &
   Install**.

### Option 2: Desktop installer (`install.cmd`, for this fork)

Builds the full roster from the command line (also handles migrating installs
from version 0.1.8 or earlier):

1. Download the latest `driversf-forza-<version>.zip` from
   [this fork's Releases](https://github.com/Somemustangidunno/driversf-forza-custom/releases) and unzip it.
2. Put your Forza `.iso` files in its `assets` folder.
   Short of space? `t` in the menu of `install.cmd` makes them smaller (six discs: 47 to 17 GB, or 12 GB
   without the cars that are built from another disc: then the discs only work together). It checks every
   file first and keeps the originals in `assets\originals` unless you let it delete them. A trimmed disc can't be played.
3. **Install every mod you want first** (Felony Rework, the mod menu, any mod with its own
   `bootstrap.lua`), then close the game and double-click `install.cmd`. A mod installed after the
   cars can overwrite files the installer changes; if you add one later, run the installer again.
   Windows may say it can't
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
- [vgmstream](https://github.com/vgmstream/vgmstream) and
  [FFmpeg](https://ffmpeg.org/) (`libavcodec`, LGPL v2.1+): decoding Forza's XMA
  engine audio.
- [Pyodide](https://pyodide.org/) and [Emscripten](https://emscripten.org/):
  running the converter in the browser Web Builder.
- [unluac](https://sourceforge.net/projects/unluac/): decompiling the game's Lua.
- [Ghidra](https://github.com/NationalSecurityAgency/ghidra) and
  [Capstone](https://github.com/capstone-engine/capstone): reverse engineering `Driver.exe`.
- Reflections and Ubisoft for Driver: San Francisco; Turn 10 and Playground
  Games for Forza Motorsport 4 and Forza Horizon.

## License

[MIT](LICENSE). The game files and Forza assets are not covered and are not
included.

Developers: see [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md).
