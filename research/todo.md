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

- [big] Spike strips and EMPs: reconsider them (the scanner blocks their lines now: `line_blacklist`). Spike strips need chatter work too:
  the units must say a roadblock's position correctly.
- [ask] Cop mode: look into ways to improve it (playing as the cop: `research/cop-mode.md` holds the ideas).
- **Fixed 2026-12-26, to be seen in the game**: cop cars spawned as Tanner's car or a Solstice. The game's spawn list holds five models and does not
  check it (Driver.exe 0x8026f0); the pool is five now, drawn again every 3 s, and AddModelType is capped.
- Unit hit and wreck reactions feel delayed.
- On a partial escape, the pursuing units spawn heading straight at the player (a Felony Rework feature): move that to the full escape.
- Traffic police don't patrol in free roam; their spawn rate during pursuits is low.
- A Chrysler 300C cop car was driven by a female NPC (Driver - Copy (3).log).
- Check for AI rubberbanding.
- Fed damage check-ins on Cross when he's hit, even at felony 4 without feds; feds occasionally checking in at felony 4.
- Regular units should announce heat changes more often.

## Scanner and chatter

- **Done 2026-12-26, to be heard**: rolls are called out before routine talk; a hit that wrecks a unit is told as the wreck (checked
  again after the static); a roadblock's hit or miss is said as he passes it; the "being spotted" bar goes when the cop does. The feds line
  was not cut off in 12 of the last 14 takeovers in scanner.log, but for escapes (the other 2 not read; fix of 2026-12-10).

- Full chatter-transcript analysis against the 10-codes list the user gave: compare with the said logs (`dsf-scanner/logs/said-*.tsv`,
  every session since 2026-12-26).

## Cars

- [rebuild] McLaren F1: drawn at a really bad LOD model. The installed one is LOD 4, the police one LOD 5; both rebuild at LOD 1 (as
  every car checked: the installed roster is patch 16, before the ladder started at LOD 1).
- [rebuild] Mercedes SL65 Black Series (police): half the door without white, and the police Camaro SS with white below the door line: both are
  the LOD 3 model only (the installed police cars show it up close); a rebuilt car draws LOD 1, then 4, both clean.
- [rebuild] Honda Civic Si (3rd gen), Mini Coopers, Mercedes 300 SEL: no front plate.
- [rebuild] Porsche Boxster very unstable, prone to rollovers: the handling floor (patch 23) covers it; drive it after the rebuild.
- Balboni Gallardo: tops out at 198-201 mph; its stripe is cut off at the badge and should have a small part in another colour
  (`downloads\Screenshot 2026-12-25 205629.png`). Their packages carry nameplates and pictures now. Idea: the Forza Superleggera front bumper to take the
  front plate off properly; custom prices for both.
- [rebuild] Saleen S281 (LOD 3 now, 1 after): the livery shows more on the LOD model than on the real one.
- Lotus Exige S: an odd shadow effect for scratches.
- [rebuild] Police liveries may look broken because they load at a lower LOD: right, the installed police cars are LOD 3 to 5.
- [rebuild] **Done 2026-12-27**: nameplates from the cars' real badges (`tools/batches/nameplate-badges.tsv`), prices for the two Gallardos, the Leaf's
  motor sound and single gear.
- The Tesla Roadster (DLC): check that it gets the motor sound and one gear too; `gamedb` of its pack, not tested.
- SRT-4: its bumper never falls off.
- Shift invincibility (a probe is installed: `[Scanner] shiftprobe` lines).
- FG Falcon: test the FM4 #5 on host 162.
- VW Beetle (1963, FH2): Forza files it as a supercar (FamilyBodyID 11), so its garage/online group is the exotics'.
- [big] New police cars: the Gumpert Apollo and the Toyota Aygo (both are in the game as civilian cars already); interceptor and sports cars with easy livery copying; lower-tier traffic cars.

## Installer and releases

- Not every FH1 and FM4 (with DLC) car appears for one player.
- An installer option that installs only the latest patches (the Felony Rework patches, the modded exe, ...).
- The big rebuild: patch logs 019 to 024 (and the FM3 set), once the user has checked the cars. Don't install through
  `install --update-cars` without `--fm3-ultimate` (its main build would drop the FM3 cars).
- A list of what can be deleted from the work folder.

## Other

- The wheel's vehicle names: update them to the new ones.
- Garage Forza logo with the performance index, the felony level and maybe the year.
- A longer colour list.
- [big] More memory (a 64-bit build would be a big task).
- [big] Logitech G29 SE: shifter and clutch support (its shifter buttons are bound to boost/ram; most shifters are 6-speed); a handbrake.
- The game resets the wheel settings to the controls file.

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
