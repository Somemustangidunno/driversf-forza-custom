# To do

The user's reports and requests that are not done yet, kept here so none is lost (parked ideas: `ideas.md`). Newest first within each
section. A line goes when it is done (the commit says what changed).

## Felony Rework and pursuits

- Spike strips and EMPs: reconsider them (the scanner blocks their lines now: `line_blacklist`). Spike strips need chatter work too:
  the units must say a roadblock's position correctly.
- Cop mode: look into ways to improve it (playing as the cop: `research/cop-mode.md` holds the ideas).
- Cop cars spawned as two Tanners and a Pontiac Solstice (the user reverted `FelonyRework_policeTypeCap`; a Driver.log copy is in the game folder).
- Unit hit and wreck reactions feel delayed.
- The cooldown timer should get longer as the heat rises.
- Cars at 250 mph or more escalate to felony 6 (still a federal takeover).
- Federal takeovers go to felony 5; cars close to the federal requirement get a state takeover at felony 4.
- Felony 2 jumps for cars a bit below the felony 3 requirement.
- The state takeover doesn't play when felony 3 is reached naturally.
- Willpower for takeovers: 25% over, not 50%.
- On a partial escape, the pursuing units spawn heading straight at the player (a Felony Rework feature): move that to the full escape.
- Traffic police don't patrol in free roam; their spawn rate during pursuits is low.
- A Chrysler 300C cop car was driven by a female NPC (Driver - Copy (3).log).
- Check for AI rubberbanding.
- Police vision should rise with each felony level.
- The player should be bustable more easily when standing still.
- Cross should issue orders more often.
- Fed damage check-ins on Cross when he's hit, even at felony 4 without feds; feds occasionally checking in at felony 4.
- Regular units should announce heat changes more often.

## Scanner and chatter

- Cops don't call out the player's car being flipped over.
- The feds-coming-in line was cut off after a moment.
- Delayed callouts for missed or hit roadblocks.
- A first hit that wrecks a unit at once plays the "hit" line, not the "wreck" line.
- The "being spotted" bar freezes on screen.
- NFS Rivals' pursuit theme a little louder while the units talk.
- Full chatter-transcript analysis against the 10-codes list the user gave: compare with the said logs (`dsf-scanner/logs/said-*.tsv`,
  every session since 2026-12-26).

## Cars

- McLaren F1: drawn at a really bad LOD model (the car looks horrendous).
- Mercedes SL65 Black Series livery: part of a door has no livery (maybe fixed already: the car hasn't been rebuilt in a while).
- Honda Civic Si (3rd gen): remove the front plate.
- Porsche Boxster very unstable, prone to rollovers.
- Balboni Gallardo: tops out at 198-201 mph; its stripe is cut off at the badge and should have a small part in another colour
  (`downloads\Screenshot 2026-12-25 205629.png`). Neither Gallardo shows its name. Idea: the Forza Superleggera front bumper to take the
  front plate off properly; custom prices for both.
- Front plates off all Mini Coopers and the Mercedes-Benz 300 SEL 6.3.
- Camaro SS: white below the door line (`downloads\oldclipcamaro.png`).
- Saleen S281: the livery shows more on the LOD model than on the real one.
- Lotus Exige S: an odd shadow effect for scratches.
- Police liveries may look broken because they load at a lower LOD.
- Manufacturer text from the real badge textures (HP2010 Viper Final Edition: `downloads\Screenshot 2026-12-25 205939.png`, `205953.png`).
- SRT-4: its bumper never falls off.
- Shift invincibility (a probe is installed: `[Scanner] shiftprobe` lines).
- FG Falcon: test the FM4 #5 on host 162.
- VW Beetle (1963, FH2): Forza files it as a supercar (FamilyBodyID 11), so its garage/online group is the exotics'.
- New cars: police cars, the Gumpert Apollo, the Toyota Aygo; interceptor and sports cars with easy livery copying; lower-tier traffic cars.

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
- More memory (a 64-bit build would be a big task).
- Logitech G29 SE: shifter and clutch support (its shifter buttons are bound to boost/ram; most shifters are 6-speed); a handbrake.
- The game resets the wheel settings to the controls file.
