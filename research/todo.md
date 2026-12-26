# To do

The user's reports and requests that are not done yet, kept here so none is lost (parked ideas: `ideas.md`). Newest first within each
section. A line goes when it is done (the commit says what changed).

Reviewed 2026-12-26 against the merged branch (rebase-v1.0.2): **[rebuild]** is done in code and arrives with the big rebuild, **[small]**
is a setting or a few lines, **[look]** needs a cause found first, **[big]** a project, **[ask]** a decision of the user's.

## Felony Rework and pursuits

- [big] Spike strips and EMPs: reconsider them (the scanner blocks their lines now: `line_blacklist`). Spike strips need chatter work too:
  the units must say a roadblock's position correctly.
- [ask] Cop mode: look into ways to improve it (playing as the cop: `research/cop-mode.md` holds the ideas).
- Cop cars spawned as two Tanners and a Pontiac Solstice (the user reverted `FelonyRework_policeTypeCap`; a Driver.log copy is in the game folder).
- Unit hit and wreck reactions feel delayed.
- [small] The cooldown timer should get longer as the heat rises.
- [small] Cars at 250 mph or more escalate to felony 6 (still a federal takeover).
- [small] Federal takeovers go to felony 5; cars close to the federal requirement get a state takeover at felony 4.
- [small] Felony 2 jumps for cars a bit below the felony 3 requirement.
- The state takeover doesn't play when felony 3 is reached naturally.
- [small] Willpower for takeovers: 25% over, not 50%.
- On a partial escape, the pursuing units spawn heading straight at the player (a Felony Rework feature): move that to the full escape.
- Traffic police don't patrol in free roam; their spawn rate during pursuits is low.
- A Chrysler 300C cop car was driven by a female NPC (Driver - Copy (3).log).
- Check for AI rubberbanding.
- [small] Police vision should rise with each felony level.
- [small] The player should be bustable more easily when standing still.
- [small] Cross should issue orders more often.
- Fed damage check-ins on Cross when he's hit, even at felony 4 without feds; feds occasionally checking in at felony 4.
- Regular units should announce heat changes more often.

## Scanner and chatter

- [look] Cops don't call out the player's car being flipped over: the game's Lua sends the scanner nothing about it, so it needs an event line first.
- The feds-coming-in line was cut off after a moment.
- Delayed callouts for missed or hit roadblocks.
- A first hit that wrecks a unit at once plays the "hit" line, not the "wreck" line.
- The "being spotted" bar freezes on screen.
- [small] NFS Rivals' pursuit theme a little louder while the units talk.
- Full chatter-transcript analysis against the 10-codes list the user gave: compare with the said logs (`dsf-scanner/logs/said-*.tsv`,
  every session since 2026-12-26).

## Cars

- [rebuild] McLaren F1: drawn at a really bad LOD model. The installed one is LOD 4, the police one LOD 5; both rebuild at LOD 1 (as
  every car checked: the installed roster is patch 16, before the ladder started at LOD 1).
- [look] Mercedes SL65 Black Series (police) livery: part of a door has no livery. It rebuilds at LOD 1; not seen yet (render_compare
  fails on this car: `NoneType has no attribute astype`).
- [rebuild] Honda Civic Si (3rd gen), Mini Coopers, Mercedes 300 SEL: no front plate.
- [rebuild] Porsche Boxster very unstable, prone to rollovers: the handling floor (patch 23) covers it; drive it after the rebuild.
- Balboni Gallardo: tops out at 198-201 mph; its stripe is cut off at the badge and should have a small part in another colour
  (`downloads\Screenshot 2026-12-25 205629.png`). Neither Gallardo shows its name. Idea: the Forza Superleggera front bumper to take the
  front plate off properly; custom prices for both.
- [look] Camaro SS (police): white below the door line; the same in the LOD 1 render (`downloads\oldclipcamaro.png`).
- [rebuild] Saleen S281 (LOD 3 now, 1 after): the livery shows more on the LOD model than on the real one.
- Lotus Exige S: an odd shadow effect for scratches.
- [rebuild] Police liveries may look broken because they load at a lower LOD: right, the installed police cars are LOD 3 to 5.
- Manufacturer text from the real badge textures (HP2010 Viper Final Edition: `downloads\Screenshot 2026-12-25 205939.png`, `205953.png`).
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

- [ask] Host-free builds (upstream's default) for the whole roster, once the test cars hold up in the game.
- README and INSTALL: the fork's parts (police, FM3, the install menu, Felony Rework) onto upstream's texts.
- Version names (upstream has v1.0.x too) and how the branch becomes master.
- The two Gallardos are hand-made packages (`forza.dsf.*`): they need a build of their own, or the big rebuild drops them.
- Check that the static-wing rule doesn't hold back upstream's active wings.
- After the merge, check hand-set per-car values made against a host (plates are done).
