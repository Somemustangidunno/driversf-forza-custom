# Credits and notices

## Upstream

This fork starts from [xob0t/driversf-forza](https://github.com/xob0t/driversf-forza) v0.3.0 (MIT licence,
`LICENSE`): the converter, the installer, the `dsfcars` plugin (`plugin/dsfcars.asi`, shipped as upstream built it; its
source is not in this repository) and the research notes are upstream's work. The acknowledgements in the upstream
README (DriverNGToolkit, Driver-SF-Traffic-Extension, driver-tools, carbin-garage, ForzaTech-extraction-tools, Ultimate
ASI Loader, vgmstream, unluac, Ghidra, Capstone) apply to this fork unchanged.

## What is not in this repository, on purpose

- **Driver: San Francisco** files and **Forza** files or discs: the cars are built on your PC from your own copies.
- **The Felony Rework mod** and the **game's own Lua scripts**: `game-mods/felony-rework/` holds only patches against
  the Felony Rework release (by its author, with credits to Fireboyd78, Soapy, WhiteSnoop, FenderBender and others, see
  its readme). You install that mod yourself, then apply the patches. Ask its author before redistributing a patched
  copy.
- **The chatter and music** of the companion scanner (recordings from the Unit Vehicles addon for Garry's Mod): the
  scanner reads them from a folder you point it at. They are on google drive in the scanner repo.

## Added by this fork

The police pipeline (`src/dsfforza/convert/police.py`, `stripes.py`, `livery.py`, the damage, material and handling
changes listed in `CHANGELOG.md`), `tools/livery_editor.*`, `tools/replayguard/`, the patches in `game-mods/` and the
changes to `tools/game/lua/dsfcars/register.lua`: MIT licence, as the rest.

## The Unlimiter (third party)

`game-mods/unlimiter/` ships a build of **DriverSF Traffic Extension / Unlimiter** (USER CAP R10) by **F3nd3rB3nd3r**
(github.com/F3nd3rB3nd3r/Driver-SF-Traffic-Extension). It is not this project's work and not under its licence; all
credit is the author's. Our build has small changes so it runs beside DSF Enhanced (it left alone the engine limits
DSF Enhanced already patches; `game-mods/unlimiter/INTEGRATION.md`). The installer puts it in `plugins` (with a
backup of any copy already there, put back by `--uninstall`); `--no-unlimiter` leaves it out. Get the original, its
documentation and any newer version from the author's repository.

## The NFS font (third party)

The release zip includes `assets/stripe_text/NFS_by_JLTV.ttf`, the **NFS** font by **JLTV** (dafont.com/nfs-font.font),
for the "NEED FOR SPEED" lettering on the front of Jack Rourke's car (`src/dsfforza/convert/super_snake.py`; without it
the lettering is drawn in Arial Bold Italic). It is the author's work under the author's terms, not this project's
licence, and it is kept out of the git repository.

## Using it

Reverse-engineering notes and tools here are for interoperability with a game you own. Do not share the built cars,
which contain the game's and Forza's assets.
