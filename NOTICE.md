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
  scanner reads them from a folder you point it at. They are not part of any repository here and must not be added to one
  without their authors' permission.

## Added by this fork

The police pipeline (`src/dsfforza/convert/police.py`, `stripes.py`, `livery.py`, the damage, material and handling
changes listed in `CHANGELOG.md`), `tools/livery_editor.*`, `tools/replayguard/`, the patches in `game-mods/` and the
changes to `tools/game/lua/dsfcars/register.lua`: MIT licence, as the rest.

## Using it

Reverse-engineering notes and tools here are for interoperability with a game you own. Do not share the built cars,
which contain the game's and Forza's assets.
