# To do

The user's reports and requests that are not done yet, kept here so none is lost (parked ideas: `ideas.md`). Newest first within each
section. A line goes when it is done (the commit says what changed).

Reviewed 2026-12-26 against the merged branch (rebase-v1.0.2): **[rebuild]** is done in code and arrives with the big rebuild, **[small]**
is a setting or a few lines, **[look]** needs a cause found first, **[big]** a project, **[ask]** a decision of the user's.

## Felony Rework and pursuits

- **In the game since 2026-12-26, to be tried** (`FelonyRework_takeoverTiers`, `...ByLevel`, `...busted*` in felonybackupmanager.lua): takeovers by
  top speed (250 mph: felony 6, 220: 5, federal; 205: 4, 190: 3, state; 175: level 2) at 25% past the level's start; vision, sight and
  cooldown by level; busted (5 s) by units up to 45 m away and only below 13 mph; the state takeover also when felony 3 is reached naturally; more of Cross; Rivals' music louder
  under a line. Is `patrollerRadius` the police's vision as it feels in the game, and do `radius` and `outsideRadiusTime` take effect mid-chase?

- **In the game since 2026-12-28, to be tried** (backup `E:/Claude/backup-lua-2026-12-28`): no police chase of another driver while an escape waits
  for its repair (the game's traffic events, the engine's `TrafficEventsManager`; `FelonyRework_trafficEvents`); a crime report is called out by dispatch and the
  patrols are the cars of the level the chase would reach (`FelonyRework_reportLevel`); more patrols (`FelonyRework_patrolCounts`), the everyday cars
  at 0.7 / 0.4 of the draw at felony 3 / 4; cop drivers in patrolling Forza cars (`patrollerAdded`); units report a new level as often as dispatch
  and Cross; a federal check-in at felony 4. `[Patrol] car added` lines show the patrols.
- Rubberbanding: none in free roam pursuits (`FelonyReworkConfig_Rubberbanding = false`; the 9999 values are missions'). The cars that slide in front: see
  how the halved police torque of the rebuild drives.
- **2026-12-28, to be tried again**: no spike strip was ever laid (planned once in six roadblocks, then dropped without a word: only roads with two lanes our way fitted);
  now 1 to 5 lanes, and "SPIKES: NO STRIP, why" in Driver.log otherwise. The mod menu's "Chase: Copy of Current Car" stopped the engine (int3 0x40E434: a second driver from the
  Orphanage in an unclaimed car); the cars are claimed first now.
- **Spike strips in the game since 2026-12-27, to be tried** (`FelonyRework_spikes*` in roadblocks.lua). [big] EMPs: `lockEmergencyBrakes` and `setLights` could do one.
- [ask] Cop mode: look into ways to improve it (playing as the cop: `research/cop-mode.md` holds the ideas).
- **Fixed 2026-12-26, to be seen in the game**: cop cars spawned as Tanner's car or a Solstice. The game's spawn list holds five models and does not
  check it (Driver.exe 0x8026f0); the pool is five now, drawn again every 3 s, and AddModelType is capped.
- Unit hit and wreck reactions feel delayed.

## Scanner and chatter

- **Done 2026-12-26, to be heard**: rolls are called out before routine talk; a hit that wrecks a unit is told as the wreck (checked
  again after the static); a roadblock's hit or miss is said as he passes it; the "being spotted" bar goes when the cop does. The feds line
  was not cut off in 12 of the last 14 takeovers in scanner.log, but for escapes (the other 2 not read; fix of 2026-12-10).

- **Done 2026-12-27, to be heard**: the transcripts against the user's ten codes (`tools/tag_lines.py`): rolling blocks, boxes and chicanes are called for as the user wants, "again" only after a first
  ram, falling back only when the cops hold back, lost and found no longer five times in 26 s, no clip twice before the others.

## Cars

- [rebuild] **Done 2026-12-27**: the Balboni (stripe, its band per paint, eight colours from the user's Hot Pursuit video and the purple); scratches
  smeared over one-piece bodies (Exige S, 599 GTO, Veyron: `mesh_fields.chassis_charts`); the SRT-4s, 599 GTO and DBR9 have both bumper records now.
  To be seen in the game. The Gallardos' Superleggera bumper is not needed: the plate is gone, crushed too.
- [rebuild] McLaren F1: drawn at a really bad LOD model. The installed one is LOD 4, the police one LOD 5; both rebuild at LOD 1 (as
  every car checked: the installed roster is patch 16, before the ladder started at LOD 1).
- [rebuild] Mercedes SL65 Black Series (police): half the door without white, and the police Camaro SS with white below the door line: both are
  the LOD 3 model only (the installed police cars show it up close); a rebuilt car draws LOD 1, then 4, both clean.
- [rebuild] Honda Civic Si (3rd gen), Mini Coopers, Mercedes 300 SEL: no front plate. (All the Minis since 2026-12-27: four were missed.)
- [rebuild] Porsche Boxster very unstable, prone to rollovers: the handling floor (patch 23) covers it; drive it after the rebuild.
- [rebuild] Saleen S281 (LOD 3 now, 1 after): the livery shows more on the LOD model than on the real one.
- [rebuild] Police liveries may look broken because they load at a lower LOD: right, the installed police cars are LOD 3 to 5.
- [rebuild] **Done 2026-12-27**: nameplates from the cars' real badges (`tools/batches/nameplate-badges.tsv`), prices for the two Gallardos, the Leaf's
  motor sound and single gear.
- Shift invincibility: no kept log has a shift back into a car that was hit (looked 2026-12-27; the probe works: a car left has no panel state). Needs one run of the
  user's: shift out of a car, hit it, shift back, hit something.
- FG Falcon: test the FM4 #5 on host 162.

- The Gumpert Apollo S and the Toyota Aygo as police cars are built (out/build-cop) and commented in police.txt until the user approves their paint.
- [on hold] New police cars (Hot Pursuit's): Hot Pursuit's liveries are Seacrest County's, only to draw ideas
  from later; the Carbon Motors E7 needs its livery taken off and one of ours. Lower-tier traffic cars.
- Paints: 16 per car is the engine's (fixed records, Driver.exe 0x88c1e0). 33 cars have more choices in Forza (19 of them more paints).

## Installer and releases

- Not every FH1 and FM4 (with DLC) car appears for one player.
- **The big rebuild is installed (2026-12-27)**: everything marked [rebuild] here is in the game, to be looked at. Don't install
  `--update-cars` without `--fm3-ultimate`: the FM3 cars would go. An install writes dsfcars.ini afresh (the user's is `speed=kmh`).

## Other

- Garage pictures with the performance index and the felony level (a mock-up was drawn 2026-12-28, top right). The number: `CarClasses` has each class's
  `MaxPerformanceIndex` (the stored 0 to 1) and `MaxDisplayPerformanceIndex` (200 to 999), linear in between, and `ClassColor`: the FM4 Enzo is S 700.
  Needs no rebuild (pictures can be redrawn). To ask: the look.
- More memory: nothing to gain. Driver.exe already is large address aware (4 GB) and uses 1.4 GB with all cars.
- **Gearboxes for the G29 in the game since 2026-12-27** (`mod_gearbox`, `mod_gearhud`, `[units]`): the GT500 driven, the other types to be tried.
- **2026-12-27**: G29 ram on L2, boost on R2, the minimap's zoom on L3 (`Input/0x046d/0xc24f/ControlSet3.txt`), off the gear paddles; to be tried.
- The game reads the wheel's buttons from `Input/0x046d/0xc24f/*.txt` at every start, so the ones set in its menu are lost: write the user's own there.

## The v1.0.2 merge

- **Done 2026-12-27**: large older packages (root version 3) load in the new plugin; the body atlas is 1024 but for liveries (a slot's file 4.8 to
  8.5 MB instead of 9 to 12.5); the governor holds a car at its fitted top speed; topspeeds.lua has what a car reaches, not what it was fitted to;
  no front plate on the DS3s.
- The new plugin loads the world with all 934 cars (test launch 2026-12-27, 1409 MB against 1369). [look] A drive with it: v102-stuck-loading	est-setup.ps1.
- "Spawn list full" is printed at every deal: once per model would do.
- **Done 2026-12-26**: README, INSTALL, NOTICE; the Gallardos (`--gallardos`, dsfforza.custom); active wings checked against upstream (five cars,
  the same movement; the Aventador's wing arms were on the bumper, fixed). VERSION v1.1.0, the next free number for both projects: [ask].
- The branch becomes main with a merge that takes this branch's tree (`git merge -s ours main` here, then main fast-forwards): [ask], after the test.
- **Done 2026-12-26**: the 19 newer upstream commits (to `a0a64928`). The own-nameplate rule, lost in the first merge, is back.
- [ask] Host-free builds (upstream's default) for the whole roster, once the test cars hold up in the game.
- After the merge, check hand-set per-car values made against a host (plates are done).
