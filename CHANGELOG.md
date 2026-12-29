# Changelog

The SFPD edition, patch by patch (`tools/batches/patchlogs/` holds each patch's full notes and the cars it rebuilds).

## Unreleased

- Less traffic at higher felony levels (100, 90, 80, 70, 55 and 45%): the units crash into fewer cars. Nothing disappears: fewer cars come after the ones that are there.
- Hot Pursuit cars: the damage fixes of v1.1.0 are in them too (the front now crumples by 18 to 46 cm at full damage, before it was 0 to 13), one outer mirror a side from the seat (the borrowed cockpit's stood beside the car's own), and no gaps beside the windscreen's pillars of the open cars.
- The Bugatti logo is drawn anew for its size: 30 round dots in a wider ring and plain white letters (the 50 dots of the real one were a jagged pattern).
- Every few minutes of a pursuit (2 to 5) the traffic is back at the game's own density for 45 to 90 seconds.
- No front plate on the Mercedes-Benz ML 63, E 63, CL 65, S65 and SLK55 (2012) AMG and the 300 SLR; the ML 63 and E 63 police cars too.
- Hot Pursuit's R8 Spyder: the front bumper of Forza's R8 5.2 (a whole grille instead of a black board), and black round the windscreen as on the R8 GT Spyder.
- Hot Pursuit's open cars have their windscreen's glass from the seat too, with its cracks (13 cars; it was left out with the roof of the closed car their cockpit is from).
- Audi R8 (2008): its side blades are black again on every paint (since v1.1.0 in the database's silver, on a light car like the body).
- Shelby GT500 (2007): white stripes on every paint and blue ones on the white car; the grey ones are gone.
- From the seat of Hot Pursuit's cars: their own bonnet (the cockpit's donor's stood there, or none), their own quarter windows, no strip of the closed car's seal at the Bentley's mirror.
- Cockpits: no more holes behind see-through overlays (the Porsche 911s' passenger door; also in Forza's 997s from their next build on).
- Carbon Motors E7 and Porsche 918: their dials show from the seat. The E7 has a round steering wheel (the Maserati GranTurismo S's, with the E7's silver V and emblem) instead of the angular one.
- Smaller disc images: `t` in the installer's menu, or `dsff iso_trim`, leaves out the tracks, music, videos and filler (six discs: 47 to 17 GB) and, asked apart, the cars whose version from another disc is built (12 GB). The cars come out the same. The originals are kept unless you say so.

## v1.1.0c

- The units' sight drops 4 seconds into the cooldown, when the scanner's cooldown music starts, not at once.
- With Cross in the pursuit the units see 30% further (it was 15%).
- The units see further before you are out of sight: 130, 140, 150, 165, 180 and 200 m by felony level (it was 110 to 150). While you hide it stays 100 m.
- Mod menu, World Tools: "Day Changer" goes through the game's own moods in the order of a day (clear day to dusk, fog, frozen); "Default" brings the game's own back. With `--menu-extras`; needs no other mod.

## v1.1.0b

- "Losing the cops in ..." really takes the time it shows: every escape was over after 20 s (the fix for it was in the pursuits where you are the cop).
- The time out of sight by felony level is 20, 22, 25, 32, 40 and 45 s (was meant to be 20 to 60).
- While you hide, the units see a little less far than at felony level 1 (100 m, patrols 450 m); seen again, or with the helicopter up, they see as far as their level says.
- The red circles round the police on the minimap show how far the units really see: they shrink while you hide and grow with the felony level and the helicopter.
- With Cross in the pursuit the units see 15% further (not while you hide).

## v1.1.0a

- Number plates back in their places (Ferrari F430, BMW 135i, Hummer H1, MR2, Sport Quattro ...): a setting for them was ignored since the rebase.
- The same car in two games or liveries has its plates in the same place (M5, M6, Z4, DB9, Fairlady Z, Transit, Focus RS); the M5's is full size again.
- No front plates on Forza Motorsport 3's own editions and the SVT Raptor; none at all on the Koenigsegg CCGT.
- The 430 Scuderia is called F430 Scuderia.

## v1.1.0

- Steering wheel: a real gearbox per car. The lever and the clutch pedal in manual cars (with a true neutral), the paddles in race cars, dual clutch and
  automated manuals automatic until a paddle is pulled, the rest automatic; 7- and 8-speed cars have all their gears. Nothing changes without a
  wheel. A G29 works as it is; `wheel-setup.cmd` sets up any other one (pedals, paddles, lever, buttons), with a shifter or handbrake of its own too.
- The handbrake button is a switch on the wheel only (one press on, one off): a controller's or the keyboard's is held as in the game, with a wheel plugged in too.
- `--author-controls` (installer menu, or `wheel-setup.cmd --author-controls`): the mod author's G29 buttons and force feedback. Boost and ram leave the shift paddles; `wheel-setup.cmd --game-controls` undoes it.
- Wheels that lack something drive every car too: without a lever the paddles shift manual cars, without paddles the lever shifts the paddle cars, with
  neither every car is automatic, and without a clutch pedal the clutch works by itself. The plugin sees what is there from its use.
- Escaping the police takes the time the countdown shows: at a high felony level it was over after the 20 seconds of the level the pursuit started at.
- The gear on the HUD goes from green over yellow and orange to red as the revs climb (a player's suggestion). It stays white in the last gear (there is none to shift up to) and is crimson from 90% of the highest rpm there.
- Nameplates: the LP Lamborghinis have their badge with black characters under the name, 19 cars whose badge was faded have Hot Pursuit's logo (with that game installed), and the Miura P400 and 18 others no longer repeat their maker under its crest.
- 119 more police cars, 196 in all: city cars (Aygo, Ka, C1, Leaf ...), hot hatches, saloons, a Transit, a Ram SRT10, classics (DeLorean, 911 Carrera RS, Mach 1), and interceptors up to the Huracan, the
  Carrera GT and the 959. Their white doors follow each door's own gaps, window line and handles, and no lettering or stripe of the car is left on them.
- The custom LP 560-4 and LP 550-2 as police cars (`--gallardos`): DSF's own model with white doors, the badge and a working lightbar.
- Police groups by Forza's own 0-60 times and top speeds. Slow city cars and everyday coupes have groups of their own, so every session has some of each: 21 police cars (7 regular, 6 sports, 8 interceptor).
- A second colour that goes with the paint: the smart fortwo's safety cell and the Corvette Grand Sport's stripes. Light on dark paints, dark on light ones, bright paints come with either.
- 14 traffic cars (the Transit, the Camry, the F-350 ...) no longer have Forza's own driver figure in the seat beside the game's.
- The Chevrolet Volt's lower skirts are black, not light grey. No front plate on the Z4 M Coupe, the Z4 sDrive28i, the HSV GTS and the Forza Motorsport DB9.
- Damage: every car's body deforms again, with the dents of the game's own car nearest to it. Bodies had stayed whole between crushed bumpers in the first v1.1.0 builds. Wings and nose dent in frontal crashes, doors
  swing open whole, the walls behind the bumpers stay on the car when a bumper is lost, number plates follow the crushed skin, and the star on a police car's door dents with it. The area round a door's handle moves with the door.
- Top speeds: some 85 cars (the 2010 Corvette Grand Sport convertible, the S2000, the F1 GT) were listed too slow in Forza's own data and stopped dead at that speed; they reach what Forza's simulation gives them.
- Badges no longer flicker into the paint or their backing (the TSX's boot).
- The Golf GTI's rear plate and the Polo GTI's front plate sit in their recesses.
- No front plate on the Beetle 1200 and 1500, the Jaguar E-Type S1, both XKR-S and the Clio V6; the Clio RS 197 has its front plate in full size.
- No stripes on police cars: the F430 Scuderia, the GSX and the Zonda Cinque had theirs back in the first v1.1.0 builds.
- Spike strips at some roadblocks from felony level 4: 35% damage, and the car spins to a halt and stands for 2.5 seconds. A line on the screen says so; an EMP does the same.
- Police EMPs: one interceptor in four and a rare sports car has one, a single shot each and 90 seconds between any two. It locks on for 5 seconds; a hit takes 25% health, shoves the car sideways and makes its
  headlights flicker. Out of its range or aim, or with the unit taken out, it misses. (Sounds of your own: `dsfcars\sounds\emp`.)
- Garage cards show each car's class and performance index on Forza Motorsport 4's scale, whatever game it is from, the felony level it draws and its
  transmission (blue arrows: an automatic with paddles).
- With a wheel, automatics, and dual clutch and automated manual cars left in D, shift for comfort: at about 38% of the highest rpm with a light foot, 60% at half to two thirds of the pedal, and as late
  as before when floored (every car shifted at 95% or later until now). `[gearbox] comfort=0` turns it off.
- Gearbox types checked against Forza's shift times: the Murcielago LP640 has its e-gear; the Clio RS 200, the HPD Fit, the 996 GT3 Cups and the SPEED World Challenge GT cars are lever cars. 68 cars with an odd shift time (a 1952 Hudson at 0 s)
  have their kind's.
- Automatics that have paddles take them, as the real ones do in D: a pulled gear is held for 8 seconds, with a kickdown on the floored pedal.
- The driver's hands match the gearbox: paddles in race cars, dual clutch and automated manuals, no stick shifting in automatics.
- Garage cards: the rating and the gearbox sign are twice as sharp, and the car's year is under the gearbox.
- Nameplates: the badges of nine more Mustangs and Shelbys (Boss 302, Cobra R, GT500 KR, 1965 Mustang ...) for their plain lettering.
- Nameplates: Hot Pursuit's model logos for cars that had plain lettering; nine logos that stood far too low (Chevrolet Volt, Alfa 8C, Taurus SHO ...) are in place.
- The SLRs are SLR McLarens; the C63 AMG Black Series has no front plate.
- Factory liveries on white cars are white again (the Audi Sport Quattro LCE, the CCGT, the Mugen Civic ...): they came out dark grey in the first v1.1.0 builds.
- A manual car stands still when it is parked with a wheel connected: the game's own hold at a standstill stays on.
- `--hot-pursuit` (unfinished, not in the menu): cars of Need for Speed: Hot Pursuit (2010) that no Forza game has. On hold until their damage is right.
- The custom Gallardos have Hot Pursuit's factory paints, and no black board where the front plate was.
- The Charger SRT8's dash display is dark, as Forza's shader leaves it, not a piece of another texture.
- As the cop, the class of the suspect's car (traffic, sports, interceptor) sets the felony levels and the units that come.
- A D (the car shifts) or an M (you do) before the gear in cars that can be both: dual clutch, automated manuals, automatics with paddles.
- The gear beside the damage bar, and the speedometer in mph or km/h: `--speed-unit` or `u` in the installer menu, or on its own with `--patches-only kmh`. An update keeps the choice.
- Pursuits: no police chase of another driver near you while your escape waits for its repair; a crime reported on you is called out by dispatch, and the
  patrols are then the cars of the felony level your chase would reach; more patrol cars in free roam; cop drivers in every patrolling Forza police car.
- Installer: `--menu-extras` adds our options to WhiteSnoop's mod menu if you have it (Random Suspect, Suspect by ID, a staged chase, every paint in Spawn Car) and stops its
  RealismMod from trying every frame on the added cars. They were patches to apply by hand. The Moods Weather option is gone.
- Installer: `--patches-only` (also in the menu) puts only patches into the game, no cars. Pick them one by one: Felony Rework, the mod menu, the speed uncap, the crash guard and the author's G29 controls (`--patches-only speed crash-guard`; without a name the first four).
- Balboni Gallardo with its own colours and stripe; nameplates with the cars' real badges; a stripe colour per paint; electric cars with their motor's sound.

- **Upstream v1.0.2** and its newer commits merged, with everything of this fork on top. Upstream's cars no longer borrow a base car of the
  game, they convert faster, and the active rear wings (R8, Veyron, SL65, Aventador and others) rise and tilt as in Forza.
- **Custom Gallardos**: `--gallardos` builds the LP 560-4 and the LP 550-2 Valentino Balboni; a game that has them keeps them.
- **Model IDs** run up to 2200 (upstream's limit). Cars an earlier version of this fork put above that are moved by the install.
- **Police**: calmer acceleration at the same top speeds (patch log 024), at most five police models in the game's spawn list, takeovers by the
  car's top speed, police sight and the cooldown grow with the felony level. A level that rises during the cooldown restarts it with the
  new level's time, and the helicopter no longer takes them back to the lowest level's.
- Everything listed under v1.0.7, which was not released.

## v1.0.6c

- **Replaces v1.0.6b**, whose police spawn list fix hung the game on LOADING. The same crash guard and a corrected `spawn-list-fix.cmd`, which also
  repairs an install v1.0.6b's script changed.

## v1.0.6b (withdrawn: could hang on LOADING)

- **Crash guard hotfix for v1.0.6a** (`plugins\dsf_replayguard.asi`, no rebuild): the pursuit crashes. Besides v1.0.7's four sites (O, P, D2, Q) it guards three more: the replay recorder's next-free-key lookup walking a stale chain (0x749a32, a felony-4 crash), its unlink of a record no longer in its list (0x74afb9) and a vehicle whose sub-object at +0x578 is not there yet (0x414516 and 0x428cdd, the second the crash as felony 5 is reached and the Felony Rework adds its cars), read as an empty one; 0x74afb9 and 0x414516 are from another player's crash dumps (2026-12-21). All through the vectored handler. Not guarded: 0xbc1d78 (a render object never created, in a third dump), which skipping would not make safe.
- **Police spawn list** (`spawn-list-fix.cmd`): at most five police models at a time. The game's list holds five and does not check it; six (v1.0.4 to v1.0.6a) overwrote its count, 26 (v1.0.7 as packaged) other memory: police spawned as Tanner's car or a Solstice.

## v1.0.7 (not released; part of v1.1.0)

- **Forza Motorsport 3 Ultimate Collection** as a source game, an advanced installer option: `--fm3-ultimate` (or the menu's advanced section) also builds the 86 FM3 cars no other game has, including the Ultimate Collection's race liveries. It needs both Ultimate Collection discs (Play Disc and Content Install Disc) in `assets/`. FM3's models (half-float vertices, their own UV regions), wheels (the stock wheel the gamedb names), engine sounds (FSB3), liveries (`HasLivery`) and digital displays (drawn dark) are read; the FM3 C-Class touring car is left out (a duplicate of FM4's).
- **Model IDs 3000..9999**: the car manager gives them out once 1..999 are taken (the plugin's `archive.high_ids`; `dsfcars.ini` max_id 10000), so the FM3 cars fit beside the others.
- **Finer cars** (patch 019, every car): the driven model tries Forza's LOD 1 and 2 first (it was LOD 3 at best), and the game reads car models up to 0x30A000 (the heap path): 334 cars were held to coarser LODs or a smaller livery by the old limit. **Bumper crush**: the structure drawn behind a bumper skin and the body inside a bumper's box crush and fall with that bumper.
- **Hosts with bumper records** (patch 017): a car whose host has no record for a bumper it has ranks that host lower; 74 cars and 4 police versions move (their bumpers can come off now).
- **Grilles** (patch 022): mesh grilles show Forza's own diamond and honeycomb patterns (Shared.zip's, FM3's loose files) instead of one flat colour: 414 cars, 40 police versions.
- **Handling** (patch 023): springs, dampers and inertia are never below the host's. A port lighter than its host had them scaled down with its mass and, light and fast, rolled over in quick direction changes (the #4 C6.R at 180 mph); 704 cars, 54 police versions.
- **Fixes** (patches 018, 020, 021): front plates off the Aveo5, SRT-4 and SRT-4 ACR, HKS Genesis, GTO 2004 and 1968, Solstice 2006, 997 GT2 2008, TOM'S T020 MR2, MC12, X5, CTS-V 2004, TT RS, Forza NSX and Fairlady Z, FM3 Boxster S; no plates on the TOM'S W123 MR-S, FM3's touring and stock cars and the 911 GT1-98; the M5 rear plates at vanilla's size (a plate's size setting now applies however it is placed); the MC12 keeps its navy lower body on the outside view; the Cayman S's pop-up wing stays down; badges Forza models at its finer LODs only are carried into the coarser ones (the GTO 2004's front badge); the Tiger Mustang's steering wheel no longer steers sideways; sun banners on the #1 Zakspeed Viper GTS-R and #81 Panoz; the FG Falcon V8 Supercars move to the Commodores' host (they had no driver model on the Neon); higher chase cameras on the #1 RS6, #10 Tiger Mustang and #24 S60 R.
- **Garage names**: a name table gives the generation or chassis where Forza's name hides it (M3 (E92), SHELBY GT500 (S-197 II)), the race class of the race cars (C6.R (GT1), XANAVI NISMO GT-R (R34 GT500)), no years; the nameplates and garage pictures show the new names. BMW Motorsport is filed under BMW.
- **Buying the Forza cars**: an option (`dsfcars\config.lua`: `register = { writeProfile = true, buyCars = true }`): the cars are unlocked, not given, and the garage sells them at their Forza price (each game's `BaseCost`, at most 8,000,000: the game's Lua refuses larger numbers).
- **Police**: the resident deal takes a fixed number of each kind of car (regular: 2 saloons, a compact, a classic, an SUV; sports: 2 saloons, 3 coupes, a muscle car, an SUV; interceptor: 2 GTs, 3 supercars, 2 hypercars, an SUV); every resident type can spawn at once (Felony Rework's type cap 6 -> 26); the MP4-12C's arch lip stays black; the RS6's livery box fill is gone.
- **Traffic**: race-livery cars stay out of the traffic by default.
- **Crash guard**: four more sites (the replay recorder's other bucket lookup, its record pool's bump branch and a garbage free-list head, and a keyed list update after a car is totalled), all through the exception handler.
- **Felony Rework patch**: a shift probe (`[Scanner] shiftprobe` lines in Driver.log) for the shift invincibility bug.

## v1.0.6a

- 2013 GT500 and its Launch Edition: the black tail panel between the tail lamps is black again. Forza's stripe mask holds it (the database's near-black stripe colour), so it was laid in the stripes' silver; `stripes.STRIPE_PANELS` gives the mask's part on the trunk's rear face its own colour.

## v1.0.6

- upstream v0.3.4 merged (2x-3.6x faster car conversion, lower worker RAM, faster garage pictures, checks and packaging). The cars come out byte for byte as with v1.0.5b: checked on the Chevelle (stripes), the Acura TSX police car, the 2010 GT500 Super Snake, the Alfa 8C (FH1), the Acura ARX-01b (race livery, decal and LOD retries), the Mercedes C-Class race car (livery atlas retry) and the Audi R10; 25-70% faster each. Upstream's new fast paths knew nothing of the fork's additions, which this merge carries into them: the livery's own colour behind a race livery (the batch texel converter filled it grey), the neutral stripe grey and the police door grey (the vectorized vertex path), the police sirens (no lamp-plan reuse for a police build), the stripe plate (the per-triangle UV path), the police category and variant keys in the threaded packager, the police boost and variant tune in the cached post-conversion step. Upstream's cut-out speed-up is left out (the fork's own cut-out, with the stripe weld and under-layer, is kept), and its reuse of a cut body at fewer LODs too (it brought back the decals a retry had dropped).
- Livery cars: a car over the size limits gives up its livery decals first (on the full entry, the traffic and other views; then on the exterior, the player's car) so that it keeps its LODs, but those retries took the first attempt's body back (the plates/exposed-geometry cache kept the body by LOD set only, since the v0.3.3 merge), so they never made the car smaller and it went down to the coarsest LODs with its decals everywhere. The cache now keys on the body that comes in. The Acura ARX-01b: full entry LOD 4/4/5, was 5/5/5; the player's car keeps every decal, the traffic model keeps the printed livery and loses the small decals (the flags). Changes the cars that retry for their decals (the race liveries that are over the limits).
- Fix: the McLaren P1 (FH2) and the police BMW X5 M failed to convert since the v0.3.3 merge (their builds were older). Since upstream v0.3.3 the chase cabin's ring and rear-half copies are decimated after the flat cells are planned (`chase_flats`), which moves a few triangles just off their atlas region, and a subsection with no flat cell then had nothing to draw them with (a crash, in v0.3.4's batch path a `TypeError`). Such a triangle is now mapped into the region that holds its centre (`chase.drifted_uvs`).
- Installer, Felony Rework patches: each file is now patched from its original (the installer's backup, or the game's file with the patch taken off it), so a file patched with an older release's patches gets the new ones instead of stopping the install as "not the original release"; the backup of the originals is made when the game was patched by hand (`--uninstall` can then put them back). Tested on a copy of the game's files: already patched without a backup (backups made, nothing changed), an older patch (replaced), an unknown hand edit without a backup (refused, nothing changed), uninstall (originals back).
- Bootstrap: the cars' `bootstrap.lua` opens the mod menu (`mo.lua`) and Felony Rework (`felonyrework.lua`) itself when they are installed and the chained bootstrap (the other mod's, kept as `dsfcars\chained-bootstrap.lua`) did not open them, so a patched Felony Rework runs when its own bootstrap was never installed or was replaced by another mod's.
- `tools/measure_peaks.py`: measures every car's conversion memory peak (one job object per car) for `tools/batches/car-peaks.json`. The table is measured again on this converter, all 846 builds (767 cars, 77 police, the Super Snake, Jack's car; 1.1 h, 8 at a time): median 643 MiB (was 1044), 195 cars over 900 MiB (was 754), 28 over 2 GB. The heaviest are unchanged: Koenigsegg CCX 10,370 MiB, CCXR 7,700, Audi R18 5,978, AMR-One 5,677, R15 4,738, Huayra 4,515, Ford GTX1 4,225 (up from 2,986: its sharp lettering), Peugeot 205 T16 4,052. Big drops: Huracán 3,842 to 586, Corvette Stingray 4,190 to 681, 2013 Viper 3,259 to 555. The 2010 GT500 (with the Super Snake and Jack's car) reserves 1,645 MiB, was 1,844. More cars build at once on the same RAM.

## v1.0.5b

- Installer: a reinstall could stop without a word before the Felony Rework patches and the speed uncap. An uninstall keeps every car's model ID for a later install (so the save's garage flags stay on the car), cars a later release drops or renames keep theirs too, and with 847 IDs kept a player's 77 police cars took IDs up to 999: the Super Snake found no free ID, the car manager raised SystemExit and the installer ended there (no error in the log; the felony patches never ran). Now a car that finds no free ID takes one kept for a car that is not installed (`car_manager.Manager.allocate`), and a Super Snake / Jack install that fails is logged and the install goes on to the felony patches and the speed uncap.

## v1.0.5a

- Installer: each car's job pool slot reserves its own measured memory peak, plus 10% (`tools/batches/car-peaks.json`, 768 cars; `port_batch.worker_ram`), not upstream's flat 900 MiB. 754 of the 768 peak above 900 MiB (median 1043 MiB; Koenigsegg CCX 10.6 GB, CCXR 7.9, Audi R18 6.3, AMR-One 5.9, Huayra 4.8, measured again on the v0.3.3 converter). With 900 MiB the pool started cars into RAM a heavy one was about to take, so a low-RAM PC paged to disk for hours or ran out of memory. A car that needs more than the PC has free now builds alone. Police and variant builds use their car's entry: the police CCX peaked at 10.6 GB like the civilian one; the 2010 GT500's entry is Jack's car's 1844 MiB (the Super Snake 1611, the stock car 1588). A car not in the table reserves 1.4 GB.

## v1.0.5

- Police: at most one classic car (model year before 1980: the 1968-70 muscle cop cars, Shelby GT500KR, Camaro SS, Charger R/T, GSX, Challenger) in the resident pot (`POLICE_POT.classics`); a deal could draw several of them.
- Installer: without the Unlimiter (`--no-unlimiter`, or none in plugins) it warns that the game hangs on the loading screen (Chapter 1, `waitingForTrafficSettings`): the police cars and the chapter's traffic need more than the engine's stock 35 model slots. That, not the police pot, is what stopped the other players' games.
- Crash guard, site E: an entry of the replay recorder whose vehicle is gone (null) is now skipped whole (no record, on to the next entry). Site E sent it to the loop's other branch, which used the vehicle all the same: sites H, K, M and N fired one after another and the getter at `0x7142b0` crashed the game (2026-12-14 22:13). Fixed at the root instead of a fifteenth site.
- Installer: the Unlimiter (F3nd3rB3nd3r's Driver SF Traffic Extension, USER CAP R10, our build that runs beside DSF Enhanced) ships with the release and is installed in `plugins` by default with its INI (`game-mods/unlimiter/`; the game does not load the converted cars without it); `--no-unlimiter` skips it, `--uninstall` removes it and puts back any copy there was. Credit in `NOTICE.md`.
- upstream v0.3.3 merged (installer optimizations: conversion workers stay alive between cars and reserve 900 MiB each, was 3.3 GB here, so low-RAM PCs build several cars at once instead of one; a heavy car, the 2013 Viper, peaked at 0.6 GB on the merged converter; a retry cache so a car that goes over the size limits does not redo its cut-outs and plates; dead code and duplicate pipeline removed). Kept from this fork: police (black paint, panels, categories), variants (Super Snake, Jack: their wheel archive), stripes (welded lift, under-layer), plates rules, the crash guard in the install, full-speed priority. The fork's measured per-car RAM (car-peaks.json) is dropped for upstream's lighter workers. The retry cache's key includes the fork's decal and livery retries.
- Crash guard: site N (`0x74c924`), the replay recorder's loop reading the sub-object of a null vehicle right after site M (crashed 2026-12-14 19:16); fourteen crashes. Log line `stock bytes J K M N:`.
- Police: the resident police pot is 20 cars (8 interceptor, 8 sports, 4 regular; up to 24 with the SUVs, the Corvette and the SWAT truck), was 25: with a chapter's own traffic set the 40 spool places ran out ("ran out of spool slots for 278", the Solstice, in Chapter 1; 198 elsewhere), and the cars after the refusal were not loaded.

## v1.0.4

- Fix: the release zip left out `assets/stripe_text/` (the lettering and badge art for the Super Snake, Jack's car and the GT500 stripes, and `gt500_10_views.npz`), so those cars could not be built from the zip. The packager now includes it. No other change from v1.0.2; if you already installed v1.0.2 from the zip, copy the folder in or reinstall from v1.0.3.
- Crash guard: four more crash sites of the replay recorder / vehicle objects (J `0x749c8e`, K `0x427090`, M `0x40d4d0`, and a vectored handler for the hash lookup at `0x74ada8`/`0x74adc8`) that Windows logged as access violations in Driver.exe while cars were being swapped in the garage; the log line `stock bytes J K M:` shows them applied. The game wrote no dump for these: turn on Windows local dumps for Driver.exe (HKLM...Windows Error Reportingocaldumpsdriver.exe, dumptype 1) to get one.
- Chase camera: v1.0.2's 1 m pull-in (4.6 m) was too close on the Porsche 911 GT2 RS, 911 Turbo (2007) and 911 GT3 RS (2007); it is now 0.5 m (5.1 m behind the car, `handling.CHASE_PULL_IN`, patch 16). Cars built with v1.0.2 keep 4.6 m until rebuilt.

- Racing stripes: no more hairlines and specks of paint in the stripes (60 or so stripe cars: Chevelle, Javelin AMX, Corvette Grand Sport, Chargers, Challengers, GT500s, Veyron...). The stripe lies 4 mm off the paint along the vertex normals; the two vertices of a seam have different normals, so the two sides lifted apart (on the Chevelle 79 points, 2.7 mm median): the normals are now welded at each point within 60 degrees (`cutout.welded_normals`; 0.04 mm median left). And each stripe has a copy of itself 3 mm off the paint under it (`cutout.BACKING_LIFT`), so a pixel that falls through a join of the top layer's pieces lands on black, not paint. Stripe triangles double.
- Badge plates: a large plate whose emblem leaves under a fifth of a triangle empty but at least 400 texels (and 5%) is now cut to the emblem (`cutout.CUT_BIG_TEXELS`): the 911 GT2 RS's hood crest drew a white wedge beside it. 38 cars' badges change.
- Maserati MC12 (2004): its lower body, sides and tail are the navy of its texture (`stripes.STRIPE_COLOUR_CARS`), not the paint: white over navy, as in Forza.
- Mod menu extras: `mo_mods.shader-colours.diff` takes the spawn menu's Set Shader/Color past Color 8 (to 40): the converted cars have up to 33 paints.
- Research (off by default): a neutral stripe baked into a per-car texture over a copy of the paint material (`stripe_plate.py`, `port_car` `stripe_plate`). It works, the palette reaches the copy, but at 1024 texels the stripe's pinstripe blurs and its edges are softer than the geometry's; kept for later.

## v1.0.2 (patches 13 to 16, the crash guard and upstream v0.3.2; v1.0.1 was not released)

- Chase camera 1 m closer (5.6 to 4.6 m behind the car) on the Porsche 911 GT2 RS (2012), 911 Turbo (2007) and 911 GT3 RS (2007), which share the RUF CTR3's camera (`handling.CHASE_PULL_IN`, patch 16). The 997 GT3 RS has no police version.
- Crash guard: a ninth guard (site I, `0x8e4bc0`) for a null-pointer crash in a vehicle's reset method (a vehicle whose sub-object at +0x550 was missing); the log line `stock bytes A B C D E F G H` gains a second number for it.
- Bugatti Veyron 16.4 and Veyron SS recolours, the Veyron plate panel and the Shelby "E" fix (patch 15); Challenger SRT8 / 392 / Rampage plates and grille (patch 14); Hennessey Venom GT engine louder and a sharper Bugatti badge (patch 13).
- Installer: `--uncap-speed` (the 207 mph unit cap and the boost cap in `Driver.exe`, 300 mph limit), categories and `[advanced]` marks in the menu, `--force` among the main options, crash guard installed by default, `--full-speed` = 10 jobs.
- Felony Rework: the nine patches are regenerated against the original release; the player's cop-mode pursuit level rises every 4 minutes; the escape willpower box is fixed.
- upstream v0.3.2 merged (applied as the v0.3.1..v0.3.2 patch; the fork's history does not share upstream's): muted Forza engine loops are skipped, the engine mix comes from Forza's own volume data (written into each sound's Wwise volume; `ENGINE_LEVEL`, the Venom GT's 1.8, is now a dB shift of that mix), DriverNGHook 0.7.2-fix2, and the job pool on PCs with little RAM (a lone job always runs, and the display says what it waits for). Upstream's tests for the engine sound (`tests/test_engine_sound_*.py`) need helpers this fork does not carry and are left out.
- Note: the builder version (the first word of `VERSION`) changed, so a build made with an older release builds every car again.

## v0.3.1-sfpd.2 (patches 6 to 13, on upstream v0.3.1)

Summary of patches 7 to 13 (the notes of each are in `tools/batches/patchlogs/`): 77 police cars (was 51); per-class police stat buffs with a floor for the slow cars (patch 12); the two Super Snake garage cars (`--super-snakes`); sound-bank IDs of police cars that shared a spool ID with a civilian car (patch 11); the SL65 police white door on LOD 3 (patch 12); the Hennessey Venom GT louder (`ENGINE_LEVEL`), the Challenger SRT8 392 police front plate and a sharper Bugatti badge (patch 13).

felonyrework (`game-mods/felony-rework/patches/`, regenerated against the original release; `economy/README.md` has the numbers): fines capped at 10,000 (at 10 million willpower), pursuit payout x5 and a bust costs x5, a speed takeover pays between the two levels, escapes pay in two parts with the willpower in the game's willpower box; state units take over at 190 mph and the feds at 220 mph with longer delays, and Cross waits a minute; attack waves of 30 s (level 2) to 120 s (level 6) with a much shorter follow distance; roadblock hit lines by car ID; the cop-mode chatter, opening and busted music; the police mission pot is dealt again each session with at least one SUV of each pool (and `dsfcars\police_pot.lua` pins a list of your own); mod menu extras and the RealismMod fix; the replay guard has seven guards.

Installer: a notice at the top of the menu and before an install says to install every mod you want (Felony Rework, the mod menu, any mod with its own bootstrap.lua) before the cars: a mod installed later can overwrite files the installer changes; run the installer again after adding one. `--force` (replace another mod's bootstrap.lua, which most players with mods need) is among the main options, not the advanced ones.

Installer: the options for the conversion pipeline and the installer's own safety steps (`--no-reuse`, `--no-save-backup`, `--skip-hook`, `--update-cars`, `--patch-log` ...) are marked `[advanced]` in `--help` and sit in a section of their own in the menu, under a "don't use these unless you know what you're doing" warning; the options a player uses (`--police`, `--super-snakes`, `--felony-patches`, `--uncap-speed`, `--traffic-mix`, `--full-speed`) come first.

Installer: the crash guard plugin (`plugins\dsf_replayguard.asi`, eight null-read crashes of Driver.exe 1.04) is now installed by default, with a backup of any copy already there, and removed by `--uninstall`; `--no-crash-guard` skips it. The release zip carries it as `plugin/dsf_replayguard.asi`.

Installer: new `--uncap-speed` patches the game's `Driver.exe` (a copy is kept under `dsfcars-backup/speed-uncap/`; `--uninstall` puts it back; the game must be closed). It lifts two engine limits: the player's boost, which stopped at 207 on the speedometer (160 mph), and the speed of every AI car in a pursuit, which was held at 70 m/s (157 mph world, about 203 on the speedometer): not only the cops but the NPC traffic and any other AI car, whatever the car's own top speed. Both now stop at 300 mph (world), about 387 on the speedometer (`src/dsfforza/build/speedpatch.py`: seven clamp sites in the path-following code are pointed at a new limit, and the boost table's 160 mph constant is raised to it; the other users of the 70.0 constant are left alone). It is an edit of the exe, not a plugin: a reinstall or an update of the game's files removes it, and the installer applies it again with the option.

upstream: v0.3.1 merged (DriverNGHook 0.7.2-fix1, the install logic in Python as `install_ops.py`, car reuse keyed by the builder version instead of per-car fingerprints, refactors of the formats and build layers; car outputs are v0.3.0's). Kept from this fork: the police, Super Snake and variant builds, FH1 DLC packs and FH2, the livery and felony work. Car reuse is now by builder version (a commit, or DIRTY with uncommitted changes: no reuse), so `install --update-cars` passes `--trust-code --rebuild-where` to `port_batch` (the earlier build's own inputs decide, not its builder version).

dsfcars: the resident police cars were not loaded because the game's spooler (spoolingsystem.lua, requestToSpoolVehicle) takes at most 18 cars (`numberOfVehicleAllowed`, a local) and stops at the first refusal ("ran out of spool slots"): with the mission's own cars 12 places were left for ours, and the deal listed the interceptors first, so no regular or sports Forza car ever loaded (felony levels 1 to 4 and the street patrols had only the game's own cars). register.lua now raises that cap to 40 through the function's upvalue (`POLICE_POT.spoolCap`; logged as `spool cap: ...`) and deals 24 cars as a fixed mix (5 regular, 10 sports, 10 interceptor first, (`spoolCap` 40; 56 and 77 cars in the pot crashed the game on loading in with EIP 0x3cb, the engine vehicle table limit of about 45 models); the pursuit uses 6 types at a time), so every kind is in the first places even if the cap cannot be raised. The Unlimiter does not touch this limit. If the loading screen hangs or the game crashes in a pursuit, lower `spoolCap` and the `order` list.
felonyrework: chasers hold back less as the felony level rises (felony_chase.lua, `FelonyRework_chaseTuning`): after an attack wave the units follow for a cooldown, 20-45 s / 25 units behind at level 1 (the original) down to 3-8 s / 8 units at level 6, and the wave itself runs 20 s at level 1 up to 45 s at level 6.
felonyrework: the Forza everyday cars are dealt into the spawn tables less often as the level rises (`FelonyRework_regularWeight`: weight 0.4 at level 3, 0.15 at level 4, 1 below).
handling: the top-speed fit reaches Forza's top speed more often: the torque it may add goes up to 2.0 (was 1.5; 55 old and heavy cars fell 2 to 9 % short, 10 still do at 2.0, none by more than 5 %), and a car that reaches over 105 % of Forza's (the 1963 Beetle: 97 mph against 73, the Vandura) is held to it by its governor (p160). Cars are not rebuilt yet.
stripes: the Shelby GT500 (2010)'s stripe mask is read from its 2048 `nodamage_lod0` atlas instead of the 1024 one, so its own "GT 500" side lettering is twice as fine (`stripe_text.fine_mask`). The Super Snake side stripe (the real car's design: pinstripes, "GT 500" and "Super Snake" cut from photographs into `assets/stripe_text/`, the Need for Speed mark near the rear) exists for the previews (`tools/snake_previews.py`, `tools/car_render.py`) and is not built.
police: the SFPD GT500 (2010) is the Super Snake: garage name "Ford Shelby GT500 Super Snake (2010)" and engine torque x 750/550 on top of the police boost (`POLICE_RENAMES`, `POLICE_TUNE`).
stripes: the Shelby GT500 (2013) and its Launch Edition have silver stripes (`STRIPE_COLOUR_CARS`; the most common colour, near-black, hid on dark paints, and the Launch Edition had none).
livery editor: a `stripe_badge` graphic (the SVT Raptor's side shape) is not drawn: the game hides it too.
plates: the Shelby GT500 (2010, 2013, 2013 Launch Edition) and the Mustang Boss 302 (2013) have no front plate.
handling: the governor (p160) is set at Forza's top speed / 0.9, so the throttle's fade starts at that speed: the police Koenigsegg CCX, fitted to 293 mph, hunted between 258 and 263 mph (0.9 x 293) in game (`TOP_SPEED_GOVERNOR_HEADROOM`).
felonyrework: the followers' distance at felony levels 1 to 4 is 20, 18, 16 and 14 units (was 25, 22, 19, 15).
dsfcars: register.lua logs the model of every cop-mode suspect and, once, what each interesting-vehicle region lists (research/traffic-roster.md).
felonyrework: Cross comes when the feds have taken over a pursuit (the takeover counts as level 4 for him), and `[Scanner] cross waiting: ...` says why he has not, every 15 s.
felonyrework: the state and federal takeovers are sent, not arrived: against a car that can reach 175 mph the level rises to 3 12 to 18 s into the chase and the state units are dealt; against one that outruns the regular cars it rises to 4 8 to 14 s in (sooner than the state units) and the interceptor class is dealt (it was: the first unit of that class near the suspect, then 5 s; interceptors from level 1). `FelonyRework_stateDelay`, `FelonyRework_takeoverDelay`, `FelonyRework_takeoverLevel`.
livery editor: the door-gap strip rule (the Stingray's) is opt-in per car (`WALL_CARS`): it blackened pieces of the Gallardo and others.
stripes: Jack's NFS mark is taller than the band and cuts the lower pinstripe, as in the photographs.
stripes: Jack Rourke's Super Snake (previews only) gets the rest of its livery from the photographs, laid on the body in 3D (`stripe_text.jack_3d`): one wide centre band with a pinstripe each side on the hood, roof, boot lid and wing (replacing the twin stripes; none on the nose), the Need for Speed mark on each rear quarter, "SHELBY NATION" with its "S" emblem in the band on the rear panel, the pinstripes closing in a box round the end of the hood band; the previews also put "NEED FOR SPEED" and the NFS mark on the black front panel.
stripes: the Super Snakes' badging in the previews (`tools/make_snake_badges.py`, `tools/snake_previews.py`): the cobra with its SHELBY GT500 / SUPER SNAKE plates on the grille and both fenders and the round badge on the boot lid, cut from photographs; Jack's car has the Shelby Nation decal (frame, S mark, lettering from the photographs) on the rear bumper band and the NFS mark beside it, not on the quarters. Not built: the badges are decals in the renderer, the cars' own emblem geometry is unchanged.
stripes: Jack's centre band is narrower (0.34 m, pinstripes 0.02 m out), the hood stripe breaks at the vent and resumes in front of it as a rectangle in a pinstripe loop, the Shelby Nation decal is the Shelby American logo (frame, CS mark, flag) with NATION after SHELBY and the rules in place of AMERICAN, INC., the boot lid badge is the stock badge's size and place (0.165 m) and upright, and the NFS mark sits beside the band under the right tail lamp.
stripes: Jack's side stripe is 7.4 cm tall as in the photographs (was 10.6), its lettering and NFS mark scaled with it; the Shelby Nation decal is smaller, its NATION in a squared wide bold face matched to SHELBY's and its frame cleaned at the seams; the rear NFS mark is bigger and lower (previews). The decal's NATION is built letter by letter to the logo's measurements (capitals 51 high, stems 16 wide, 0.25 oblique), SHELBY is the logo's own.
felonyrework: `FelonyRework_forzaSuspectCars` adds six random Forza everyday cars of the interesting-vehicle lists as a second suspect entry for the player's cop car, on a chance of its own (`FelonyRework_forzaSuspectWeight` 0.3 against the game list's 1; `FelonyRework_forzaSuspectLoadedOnly = true` keeps it to cars that are loaded already, as loading Forza cars in free roam crashed the game before).
stripes: Jack's rear bumper band carries the Shelby American, Inc. logo as it is (`_shelby_american`, 0.28 m wide, the logo's proportions); the SHELBY NATION variant is kept (`_shelby_nation`, assets/stripe_text/shelby_nation.png) and not used.
stripes: the NFS mark in Jack's side stripe is cut as in a close photograph of it: the band's own colour with the logo's outline, the gap between its two shapes and its pocket in the stripe's light colour (not a filled mark); the rear NFS mark is lower, beside the band.
stripes: the 3D decals take the artwork averaged over each texel's footprint and ink a texel from 30 % covered (the NFS mark's points are only a texel or two wide at 3 mm per texel and were dropped by a point sample).
police: the SFPD Super Snake (GT500 2010) is 20 lb heavier (`POLICE_EXTRA_KG`). Planned, not built (research/custom-cars.md): the Super Snake 20 lb heavier than the GT500, Jack's GT500 850 hp.
police: the SFPD Super Snake's top speed is fitted to 211 mph before the police boost (about 243 with it), not the GT500's 198 (`POLICE_TOP_SPEED`). Planned: Super Snake 211 mph, Jack's GT500 +40 lb over the GT500 (850 hp kept), Jack's GT500 about 235 mph.
police: the SFPD Super Snake (GT500 2010) has the Super Snake's badges (`convert/super_snake.py`: stock cobras out, textured badges on the grille, fenders and boot lid: the art in a free pocket of the car's atlas), no stripes; GT500 cop door star 0.85, F50 0.55; Viper SRT-10 door follows its shut line (`wall_facing`).
install: `--super-snakes` builds and installs the Shelby GT500 Super Snake (2010) and Jack Rourke's Super Snake as garage cars of their own, `supersnake.fm4.FOR_ShelbyGT500_10` and `jack.fm4.FOR_ShelbyGT500_10` (`convert/variants.py`, `port_car --variant`, `port_batch build --variant`; builds in <out>-supersnake and <out>-jack): the GT500's files with the Super Snake badges (`super_snake.py`), the side stripe design of `stripe_text.py` (white on the Super Snake, dark grey on Jack's), engine torque x750/550 and x850/550, mass +20 and +40 lb, handling fitted to 211 and 235 mph; Jack's body is a flat white (`super_snake.whiten_body`). Jack's also gets the Ford street hood and the thin skirts (Forza's own `hoodd`, `skirtLb`, `skirtRb` for `hooda`), dark wheels (`wheel_dark`), the black lower front panel (`super_snake.black_front`), and his centre band, NFS marks and Shelby American logo laid on the body's paint (`stripe_text.jack_3d` from the conversion). The black front panel carries "NEED FOR SPEED" and the NFS mark in grey flat cells (`super_snake.front_panel`, 176 triangles), and the wheels are the TSW Hockenheim R's, read from `Media/wheels/TSW_Hockenheim_R.zip` on FM4 disc 1 (`variants.wheel_zip`, `port_car.extract_wheel`, `load_car(wheel_archive=True)`; each variant builds in a cache of its own, `<out>-<variant>/cache`) with their light texels darkened. Not built: the Shelby Nation decal (kept, unused, as asked). A scratch build of each took 100 to 120 s and linted; not seen in the game.
plates: a rear plate on the plain body within 12 cm of the Forza trunk lid or rear bumper takes that section's damage panel (`_mount_section`): audited on all 767 cars, 58 plates hung on a panel other than the one they sit nearest (the TT's boot-lid plate on the bumper, a Camaro's bumper plate on the chassis).
damage: a wing or spoiler within 3 cm of the Forza trunk lid goes with the host's boot panel (`_wing_on_trunk`), not the nearest host panel: 138 wings sat on the chassis and stayed behind when the lid crushed.
livery editor: the car's surface is depth-tested per pixel instead of drawn in centroid order (the Raptor's bed liner and rear door showed grey shards over the paint).
plates: a Forza plate quad now goes with the body panel nearest under it, not the section the Forza file filed it under (the A4 Avant's sits in bumperFrameR behind its tailgate, so it was crushed and dropped with the bumper). Rebuild a car to get this.

Felony rework: street patrols are on again: the regular (everyday) Forza police cars are in the free-roam patrol spawn tables (the cars are resident now, nothing is loaded in free roam; FelonyRework_patrolLoading = false turns it off).

Police pools: the police list has a new split. [regular] is the everyday cars (the retro muscle cars, Ford Explorer and Taurus SHO, Acura TSX, Toyota Prius, smart fortwo), which patrol at felony 1 to 4 with the game's own patrol cars; [sports] is the other standard cars (the former [regular]), from felony 3; [interceptor] is unchanged. The Crown Victoria and the ASYM patrol cars no longer leave at felony 3 (they stay to level 4 like the Charger and the Escalade). Needs dsfcars' register.lua and the felony patches reinstalled; no car is rebuilt.

Police liveries: the Dodge Charger R/T 1969's white roof reaches down its sloping sides to the window frames (the roof tweaks roof_drop, roof_facing and roof_wide).

Police liveries: the Buick GSX's white roof runs down its C-pillars to a clean line at the window corner instead of a ragged stair of triangles (new roof tweaks roof_level, an exact height cut, and roof_groove; its roof_drop, roof_facing and roof_wide are widened too).

Felony rework: air support. While driversf-felony-scanner's helicopter is on station (it writes airsupport.txt in felonyrework/), the cops' felony radius is 1.5 times larger (FelonyRework_airSupportWatch sends the widened settings with Chase.SetSettings / Getaway.SetSettings, and back to normal when it leaves). Not tested in the game: whether the engine takes new settings mid-pursuit is unknown.

Livery editor: with a brush tool and the mouse button held down, an arrow key drags the brush one cell that way.

Livery editor: the door's shut line and other seams between paint and white are drawn dark in the picture, not as the mid grey of a half-covered pixel.

Livery editor: brush cells on the edge of a large painted shape were sometimes left out (the shape's outline was simplified by a whole cell, and its triangulation could drop slivers); the outline now keeps to half a cell and must cover it exactly. Cars with many brush cells convert slower for it.

Livery editor: the picture's white is drawn at its true size (a cell is white when the white covers half of it), no longer a pixel fatter, so brushing a cell and applying no longer leaves a fringe that needed brushing again; the LOD 2/3 copy of LOD 1 is faster.

Police liveries: LOD 2 and 3 copy LOD 1's white (a paint triangle goes white when half of it is white on LOD 1 in the side view) instead of running the door finder and the livery shapes again; their large triangles gave wedges and gaps. The livery editor (tools/livery_live.py) and the converter cut the brush's white in one pass.

Build speed: each conversion worker's job pool slot now reserves its car's own measured peak memory (times 1.2, out/cache/car-peaks.json, written by every build), not the 3.3 GB worst case of the biggest car; most cars peak at about 1 GB, so a pool that held 4 workers on a 31 GB PC holds all 8 to 14 (5 cars: 108 s, then 78 s). A car never measured still reserves 3.3 GB, or with --full-speed 1.4 GB. The build says when the RAM budget is what holds workers back. (Upstream issue #617 describes the same limit.)

Felony rework (felonybackupmanager.lua): the state units and the federal takeover now count from the right car being near the suspect, not from its joining the chase: 5 s after the first Forza regular car (state, level 3) or the first interceptor or SWAT truck (feds, level 4) comes within FelonyRework_takeoverNear (150 m) of the suspect; before, 15 to 20 s and 25 s from joining.

Car list: the Horizon `_HZN_` versions of FM4 cars (Ferrari 360 Challenge Stradale, 512 TR, Mercedes CLK GTR, Nissan R390) and the two same-model copies (VW IE Corrado, Ford Fiesta PLAYER) are no longer built while their counterpart can be built from the discs at hand (port_batch.superseded); without FM4 the Horizon ones are built. The FH1 showcase Mini Cooper S, Abarth 500 and Peugeot 205 T16 are gone. The VW Corrado (1995) and Ford Fiesta (2009), the same model in several games, are built from FM4 first, then FH1, then FH2; the Audi RS 5 and Jaguar XK120 (FM4 DLC cars, more detailed than FH2's copies) are built from FM4. Police: Maserati GranTurismo S interceptor; the Ford Shelby GT500 (2010) is a regular car, the 2007 GT500 and the Porsche Cayenne Turbo are interceptors.

Racing stripes: a stripe triangle is kept whole only when the mask hides under 2% of it (was 20%): a coarse LOD's triangle is large, and the other fifth drew lobes of stripe beyond the mask (the Ford GTX1's hood and the 2010 GT500's side). The stripe geometry now follows the mask to 0.95-0.98 (was 0.91-0.94) on every LOD, at about 20% more stripe triangles; a car's full entry grows by about 2%. The Ford GTX1's stripes stay the database's grey (Forza's own photos show a silver-blue stripe, not white).

Handling: the race-car grip raise is reverted (race cars shook while moving); they keep the fitted handling of every other car.

Windscreen sun banner (F430 GT, F1 GTR): the windscreen is cut at one height on every LOD, triangle by triangle, instead of picking whole triangles (the coarse LODs' few windscreen-tall triangles drew a jagged black edge that reached into the glass).

McLaren F1: the rear plate stands 4.5 cm out of the grille (was 2); the police car's right side no longer has more white than the left on the distant LOD.

Police cars: a coarse LOD whose body paint is a tiling material (the SL 65 AMG Black Series' LOD 3: 4 white triangles of 809) now gets its white doors from the door box, so the car is no longer black from a distance (Shift view, other cars); the log has "police white triangles per LOD". Needs the police cars rebuilt.

Felony rework: the unified pool and the police rotation are dealt every 3 s (was 8), and every loaded police car is a candidate (all 51 are resident), so the pursuit shows far more variety.

Felony rework: the time out of sight needed to escape is 20 s (was 30) when you are the suspect and 15 s (was 25) for the AI suspects when you are the cop (`felonygetawaydata.lua` `outsideRadiusTime`, `felonychasedata.lua` `escapeTime`; the per-chapter 10 s values stay).

Installer: new `--felony-patches` (needs `--police`) applies the Felony Rework patches to the original mod, with backups that `--uninstall` restores (`src/dsfforza/build/felonypatch.py`). `--agencies` (CHP/FBI liveries) is disabled for now: every police car is SFPD.

A Forza wing no longer takes a host's hinged spoiler record (host 240's swung the 997 Turbo's and 911 GT2 RS's wing with the speed): every wing is fixed.

Felony rework: every escape needs a repair to be complete ("REPAIR YOUR CAR TO FULLY ESCAPE!"); a car that escapes undamaged gets 1% damage so there is one; spotted again in the repair wait there is no fine to pay; a cop car wrecked by the suspect repairs 30% of the suspect's car. (The repaint idea was dropped.)
Felony rework: a car that can reach 170 mph raises the felony level to 3 once the chase has a score (no spawn changes; `[Scanner] state rule raises ...`).
Felony rework: the Crown Victoria and the ASYM patrol cars stop spawning from felony level 3 (the Charger and the Escalade stay to level 4).
Scanner: the suspect's parts are announced from the panel state (a panel hanging, a panel gone) with the part the panel is (bumper, wing, door, bonnet, boot) and lines tagged loose / gone (tools/tag_lines.py), not guessed.
Plugin: `tools/panelstate` (dsf_panelstate.asi) gives Lua the panel and wheel state of a car (`GameVehicleResource.getPanelState`, `getPanelStateSim`, `getWheelState`); the felony rework prints it as `[Scanner] panels ...` (probe, not used by the scanner yet).
Felony rework: playing as a cop: the scanner follows the pursuit too (`[Scanner] cop start|end`, the state, units, collisions and stunts of the suspect), the pursuit has a level counted from time, chasers wrecked and the suspect's route (not on the HUD), and the backup uses the same pool rules as the pursuit where you are the suspect; felony_chase.lua calls the scanner's hooks.
Plates: the Chevrolet Corvette Grand Sport (1996) wears no front plate. HUD: a car takes the vanilla model nameplate only when its exact model name is DSF's (no family fallback): every Corvette had the one "Corvette" plate.
Sound: `engine_sound convert --whine` previews a transmission whine for race cars (a tone at 0.3 Hz per rpm and its octave in the engine set A); not in the builds, see research/ideas.md.
Sound: the electric cars (Nissan Leaf, Tesla Roadster S, the police Roadster too) have no engine sound: their engine bank is silent (`engine_sound.electric_engine`, `engine_sound convert --electric`) instead of the host car's petrol engine; takes effect when they are built again.
Felony rework: top speeds for every Forza car; one whose handling could not be fitted (the Nissan Leaf, the Tesla Roadster) gets its host car's.
Felony rework: against a car that can reach 175 mph (and is not fast enough for the interceptors) the Forza regular cars come from felony level 1, and the first one in the chase raises the level to 3 (before, the level rose at once); the same way the first interceptor raises it to 4. While it has not joined, the next chaser the game spawns is a regular car (the cop pool holds only regular cars); with none loaded the level rises at once as before.
Felony rework: against a fast car (195 mph and up) the interceptors that join the chase from felony level 1 no longer end it at once: the feds take over (level 4) 25 s after the first one has joined (FelonyRework_takeoverDelay), and the scanner announces the takeover when the level reaches 4, not when the interceptor joins.
Felony rework: repairPrompt, which the repair wait called, was defined nowhere: the call failed, "REPAIR YOUR CAR TO FULLY ESCAPE!" and "FULLY ESCAPED" never showed and "[Scanner] repaired" was never printed; it is defined now (the primary text prompt, as the crime report's). Police Viper: the white door and the star are on both sides (door_box, star centred on the box); before, the left door was black and its white was on the rear quarter.
Police cars: the SUVs (BMW X5 M, Ford Explorer, Porsche Cayenne) carry the Cadillac Escalade cop's push bar (read from the game like the Charger's), 62% of the bumper's width, standing on the bumper's bottom; takes effect when the police cars are built again.
Police cars: the BMW X5 M and Porsche Cayenne ram bars are 30% bigger again and 8 cm higher (CAR_TWEAKS ram_size, ram_lift), still within the bumper's width.
Police cars: the ram bar is 30% bigger than before (the Charger cop's bar scaled to the car), at most 95% of the front bumper's width; the BMW X5 M and Porsche Cayenne carry it too (CAR_TWEAKS ram_bar); takes effect when the police cars are built again.
dsfcars: the police cars resident in the mission pot are 12 regular and 7 interceptors (7 and 4 before), plus the Corvette and the SWAT truck: with the Unlimiter there are slots for them; if the loading screen hangs or the game crashes, put POLICE_POT back to 7 and 4 (tools/game/lua/dsfcars/register.lua).
Felony rework: a cop car wrecked by the suspect repairs 10% of the suspect's car (was 30%).
Felony rework: a cop car wrecked by the suspect no longer repairs the suspect's car for now (`FelonyRework_wreckRepairAmount = 0`).
Felony rework: the state units' level 3 (against a 175 mph car) takes effect 15-20 s after the first regular car joins, not at once (`FelonyRework_stateDelay`).
Felony rework: the regular cars no longer leave the chase all at once at felony 5 (at most 2 a step, and 3 stay until two interceptor-class cars, Cross's Corvette included, are in it): the suspect was left alone for the seconds the interceptors take to spawn.
Felony rework: the hit zone of a cop that the suspect rams (front, rear, side) is read from the cop's heading (its facing, calibrated by the cars that are moving) instead of its velocity, which the hit has already changed: a T-bone was often called a rear hit.
Felony rework: the "repair your car to fully escape" prompt is shown again every 25 s (four times at most) while the repair is pending, since the game's "enter garage" prompt near a garage can take its place; it prints "[Scanner] repair prompt N".
Police cars: the star on the doors is sized like the vanilla cop's, about half the door's width and 70 % of its height (a small door gets a smaller star, same proportions; before, a fixed 0.40 m picture of which the star was 80 %); takes effect when the police cars are built again.
Lamps: a front lens that is one flat tint over the whole lamp (the Corvette C6.R's yellow lexan covers) is left out and tints the lamp behind it when a quarter of its rays reach the lamp (was half): it was a solid plate over the lamps in the game; the lens report names how many (on_lamp).
Stripes: the Corvette Grand Sport (coupe and convertible) has white stripes and hash marks and the Audi R8 (2008) black side blades and wing stripes, whatever the game database lists for most of their paints (stripes.STRIPE_COLOUR_CARS); takes effect when the cars are built again.
Police cars: each point of the star sits on the door's own surface (read from the door's triangles) plus 6 mm, so a curved door (the Veyron's) no longer cuts into the star; takes effect when the police cars are built again.
Felony rework: the state line names the nearest cop (near=, nearmodel=), so the close-to-the-suspect lines come from that cop.
Felony rework: the collision line names the car it hit (id=), so the rammed cop is the one who reports it.
Felony rework: prints "[Scanner] car joined id=X model=N" for every chaser and the id in the dismissed / wrecked / cross-here lines, so the scanner gives each car its own voice.
Felony rework: prints "[Scanner] cross others=N" (other Corvettes in the chase beside Cross).
Felony rework: other Corvettes can spawn while Cross is in the chase (felony level 5 and up).
Felony rework: the Forza regular police cars join from felony level 3, with the state units; felony levels 1 and 2 are the game's own patrol cars only.
Felony rework: the felony level thresholds are higher again, as fast cars start at level 3: level 3 at 6500 (4500 before), 4 at 10000 (7000), 5 at 30000 (20000), 6 at 55000 (40000); `heat3Score`/`heat4Score` join `heat5Score`/`heat6Score` in felony_getaway.lua.
Felony rework: a roadblock is rolled first and announced (`[Scanner] roadblock outlook approved|denied`), then built 8 seconds later with that roll, so dispatch can answer the unit's request by what the game is about to do.
Felony rework: Cross (a Corvette ZR1, model 265, with a target marker over his car) joins the chase once at every felony level from 4 up, as a normal chaser with no buffs (`[Scanner] cross model=265 | here | gone`).

Felony rework: when the feds take over (the first interceptor or SWAT truck joins a chase) the felony level goes up to 4 at least, by raising the felony score to 7000 (`FelonyRework_takeoverScore`).

Cars on both FH1 and FM4 are built from FM4 where FH1's version is a small traffic car (under half the size): the Beetle, Prius, Leaf, Taurus SHO and PT Cruiser. The others still come from FH1 (`TRAFFIC_SIZE_SHARE` in `build/port_car.py`).

Felony rework: the pursuit pool is the original one again: the game's own patrol cars and the Forza regular cars are one equal list at levels 1 to 4, the interceptor class and the Corvette one at 5 (or from 1 for a car that reaches 195 mph); no rhino: the Raptor is an ordinary interceptor.

Felony rework: felony level 5 starts at 20000 willpower and level 6 at 40000 (`heat5Score`, `heat6Score` in `felony_getaway.lua`; 12500 and 25000 before), the level 6 end score follows; up to 8 cop car types in a pool (6 before) and 10 resident Forza regular cars (7 before).

Felony rework: the regular cars leave a level 5 chase (or a fast car's) only once an interceptor is within 150 m, those over 200 m away at once, all after 25 s (`FelonyRework_dismissNeedInterceptor`): the chase no longer thins out before the interceptors arrive.

Felony rework: the game's own patrol cars and the Forza regular cars are one list in the pursuit pool, every car as likely as any other (the game's own still stop above level 3).

Felony rework: a traffic stop fine is capped at 100000 willpower (`maxTicketCost` in `felony_getaway.lua`).

Felony rework: an escape in a damaged car is complete only after a repair (until then the car is a reported vehicle patrol cops can spot; spotted again, the escape is undone: felony score and willpower back, and the cop has found a wanted suspect); the fast-car rule is a car that reaches 195 mph (`dsff topspeeds` writes the table, the installer too).

Rear wings stay fixed on every Forza car (`ACTIVE_SPOILER_CARS` in `convert/damage/plan.py` is empty): the host's spoiler hinge only rotates, the real active wings rise and tilt, and their keyframes (`car_animations_*.gr2`) cannot be read. Rebuild the 997 Turbo, Veyron, LP700-4 and the other cars with wings to apply it. Scanner game lines: collision, escaping, roadblock distance and cutscene flag (`game-mods/felony-rework`).

Police agencies (CHP regular cars, FBI interceptors with slicktop lights; `convert/police_agency.py`) are written but off until the liveries are finished: `--agencies` turns them on. Every police car with a push bar has the Charger cop's bar (X5 M, Explorer, 300C, Taurus SHO, Cayenne, Challenger, Shelby GT500 2010); the Volvo S60 has none.

Police badge on every LOD: the star now has its own geometry on each LOD (LODs 1 to 3 the full badge with its lettering, LOD 4 the star and its outline, LOD 5 the plain star), set on that LOD's own door surface, so it shows from other cars and in the Shift view (masks 4, 8, 16 use LODs 3 or 4, 4 and 5; before, the star stopped at LOD 3 and 38 of the 77 cars had none from another car). Its triangles are fitted to the door by sampling the surface at 15 points of each triangle and splitting where it strays more than 3 mm (LOD 1), up to a share per LOD (1800, 1100, 800, 260, 60 for both doors): a character line a few cm wide (the Challenger R/T's) no longer swallows the star, and a flat door keeps about 400 triangles. The surface is read in the badge's own area (the door box can be one small window of the car), from every side-facing triangle including the flanks of a crease (`SURFACE_FACING`). The earlier fixed 3 cm subdivision (8.5k to 18.6k triangles per LOD) is gone.

Police door paint: the door's top follows the window's lower edge at each z (the windows of the door only, the sill and not the slanted ends up the pillars: `BELT_RISE`, `police.belt_y`), not one height from the lowest point of the front window; the door's window is the first glass piece nearly as wide as the widest (the Gallardo's and MP4-12C's small front quarter window is not the door), a second piece is a rear door only when it is as wide as the first (the 850 CSi's quarter window was); `car_frame` takes the One-77's `glassLM` and the F50's `glassLR` (they have no `glassLF`, so they had no frame: no white doors and no lightbar). The white never goes on a mirror, a wing or spoiler, a lid or a bumper (`NO_WHITE`: the RS3's, Focus ST's and Golf's spoilers, the Challenger's mirrors on the coarse LODs), and not on the door's inner face (a closed-shell door is joined to its skin: normals facing out, and a triangle more than 3.5 cm behind another picked one is dropped: the Ferrari 360's inside of the door). The coarsest LODs (4 and 5) cut the paint to the door's shape instead of taking whole triangles, unless that makes more than 1.5 times as many (`CUT_GROWTH`): the Explorer's coarse model drew white wedges across its side.

Police livery file: a door outline marked on the civilian car (or on the cop) becomes `door_poly` (the F50, One-77, Viper, Diablo SV, MP4-12C, 850 CSi): that shape is the door, no door finder, the badge in its middle; pink and red marks on screenshots (registered to the car by the two wheel hubs, scratch tool, not in the repo) became `fill` and `clear` shapes for the RS3, Camaro ZL1, Corvette Z06, Charger R/T, Focus ST, Golf GTI, V12 Vantage, Ferrari 360, Prius, GranTurismo S and Boxster S. New tweaks `star_dz` (the badge along the door: the RX-8's is 13 cm forward) and `star_scale` (the Zonda Cinque's is 15% smaller). All ram bars are off the police cars for now (`ram_bar` removed from every CAR_TWEAKS entry; the Explorer's wheels had come out black on the road and blue in the garage with the bar's flat section in its material table; the code stays).

Racing stripes: a mirror whose UV lies on fixed-colour texels (the 2007 GT500's: dark texels the paint mask also marks) takes the texture's own colour, not the stripe's (the mirrors were grey); the 2007 Shelby GT500's stripes are white (its texture and the game's pictures; the database's #646464 was too dark).

Smart fortwo (civilian): the safety cell (`body_3`, white in the car's data) is a flat black cell (`livery.FIXED_LAYERS`). Windscreen sun banner: the flat banner takes the colour of the artwork under the cabin's own banner strip (black for the F430 GT 62, 83 and 89 and the F1 GTR 41, blue for the 90, white for the F1 GTR 43), not always black. Parts whose coarse LOD lies metres off the part are cut of that LOD (`forza2dsf.materials._without_stray_lods`: the BRZ's skirtRe and skirtRg at LOD 5 stretched its box, so its garage picture was a small car on a huge floor shadow); a 7 m bounding box with 1250 kg is no truck (FH2's boxes are bigger than their cars: the BRZ had the VW Camper as its host).

## Patch 6

Police door and roof panels on the shared paint (they scratch and dent, vanilla cop grey), resident police cars, one pool by felony level, dismissal of regular cars, roadblock cop drivers

## Patch 5

Engine sound silent loops, ten more Forza Horizon 2 cars, police cars kept across installs, felony levels decide the police cars, traffic thinned in a pursuit

## Patch 4

SFPD police cars: finished liveries (door shapes from your marked screenshots, smoother star, lightbar lights in the game's orientation, police stat boost, Corvette door), livery editor, F430 GT windscreen banner; every changed file is in the update

## Patch 3

McLaren P1 wheels and steering at speed; Ferrari F430 GT windscreens dark and opaque like Forza's; 51 SFPD police cars (install with --police)

## Patch 2

McLaren F1 plate, 599XX, Corvette C6.R headlights, racing stripe lettering and gaps, Noble M600 engine cover, M3 Design sharpness

## Patch 1

Race liveries and racing stripes, no-plate and hand-placed plate cars, FH2 cars (the changes after v0.2.2)
