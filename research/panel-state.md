# Reading which panels a car has lost (Driver.exe 1.04, static analysis, not tested in the game)

Why: the scanner's lines about a suspect's car mention a part that is hanging or one that fell off; the Lua API has no getter for either
(`GameVehicleResource` only writes: `removePanel`, `removeAllPanels`, `forceOpenPanels`, `detachWheel`, `applyDamage`). The state is in the
vehicle's memory. Addresses are Driver.exe's (image base 0x400000, no ASLR); read from the binary with capstone, nothing was run.

## What the binary says

- **Lua function table.** `GameVehicleResource`'s functions are 16-byte entries in .rdata, `{name, handler, param spec, doc}` from about 0xDFDCB8:
  `applyDamage` 0x6516D0, `resetDamage` 0x6518E0, `forceOpenPanels` 0x6529E0, `removeAllPanels` 0x652AE0, `removePanel` 0x652BB0,
  `detachWheel` 0x652CA0, `setInfiniteMass` 0x652F20, `setNoVisDamageOnRear` 0x652F80 ... The handlers are Lua C functions (the game's own
  wrappers: 0x5E9410 type of argument, 0x64FA80 / 0x5F6870 userdata with the type descriptor 0xDFD7D4 = GameVehicle, `[userdata]` = the vehicle object).
- **Panel commands.** `0x8D5580` (thiscall on the vehicle object, `ret 0x14`): `(command, panelID, ...)`. `removeAllPanels`
  and `removePanel` pass command 4 (panel -1 = all), `forceOpenPanels` command 3. It calls `0x8D2C00(panelID, mode)`: walks the panel records of
  the vehicle definition (`[veh+0x5B4]` then `[+0x4550]` an index list, `[+0x485C]+0x60` the table, 80 bytes per panel, the Lua panel ID is the
  word at +0x0A, the panel's bit index the word at +0x2A) and calls `0x8E5F40(bitIndex, mode)` on `[veh+0x558]`.
- **The state object** (`[veh+0x558]`; the vehicle simulation object keeps one too, at `+0x1300`) holds three 64-bit masks, one bit per panel:
  - `+0x00` / `+0x04`: set while the panel is **there** (cleared by mode 4);
  - `+0x08` / `+0x0C`: set for mode 2;
  - `+0x10` / `+0x14`: set for mode 3.
  `0x8E5F40(bit, mode)` sets them (mode 4: clears the first mask; 2: sets the first and second, clears the third; 3: first and third; else only the first);
  `0x8E5FC0(bit)` reads: **4 = gone**, 2, 3, else 0 = intact. Mode 3 is what `forceOpenPanels` asks for (open, hanging); 2 is the state before it (my reading,
  not seen in play).
- **The game's own damage** (`0x87D200`...) walks the panel list of the simulation object (count at `+0xAE0`, list `+0xAD4`, table `+0xAAC`, stride 80) and sets each
  panel's mode to the one its damage threshold gives (`[record+0x2C]`, records of 0x3C bytes at `[sim+0xC04]`): that is why panels need low health.
- **Wheels** have their own flags: `byte [veh+0x5DD+wheel]` = 1 once detached (`0x8D2CC0`).

## What it takes

1. A native piece, because Lua cannot read memory: a small ASI (the LLVM toolchain in `tools/replayguard/build.py` builds an x86 one) that
   returns, for a `gameVehicle`, the panel modes (and the detached wheels) to Lua; it needs a way into Lua (a handler of the function table replaced,
   or `lua_register` on the game's state) and the engine's own push functions, found the same way as above.
2. Panel names: the record's role is not named in the binary; a name per car comes from the car's damage definition (the ported cars' `DamagePlan`
   knows bonnet, boot, doors, bumpers).
3. A test in the game, with a car at low health: which modes appear, and that 3 is "hanging" and 4 "gone".

Not done: the plugin, the names, the test.

## First findings from the game (probe, 2026-11-25)

- The plugin works: `getPanelState` and `getPanelStateSim` return the same masks for a fully simulated car; a car far away returns nothing.
- **A panel goes mode 2, then mode 3, then is removed.** Seen on the player's car (26 panels) as its damage rose: mode 2 from damage 0.19, mode 3 from 0.50,
  the first panels removed between 0.54 and 0.80 (3 gone at 0.80, 5 at 0.98). Mode 3 is the state before a panel falls ("hanging").
- **A panel's role is the word at +0x0A of its record**, the same numbers as `convert/damage/core.py`'s ROLES (38 chassis, 37 front structure, 35 / 36 front /
  rear bumper, 33 / 34 front wings, 4 bonnet, 5 boot, 124 hatch, 31 / 32 front doors, 54 / 55 rear doors, 40 / 41 mirrors, 50 / 51 headlights, 8 glass). The bit
  of the masks is the word at +0x2A. `getPanelRecord` gives both; the scanner builds bit -> role per car model from the probe's `[Scanner] panelrec` lines.
  Check: both 269 cops had bits 15, 16, 17, 19 in mode 2 after a front hit: front wings, front bumper, bonnet.
- The wheel flags (`getWheelState`) read 1 for one wheel of an undamaged car: not what I took them for; unused.
