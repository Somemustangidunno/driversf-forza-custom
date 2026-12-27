# Playing as a cop: what the felony rework and the scanner do there, and what to port

> **Work in progress.** Playing as a cop is not finished: the scanner's cop-mode chatter and music, the takeovers (none is triggered in cop mode yet) and the mod menu's Random Suspect and Suspect by ID are only lightly tested.

Read from the game's scripts (`felony_chase.lua`, `felony_suspiciousvehiclemanager.lua`) and the felony rework's
(`felonyrework.lua`, `felonybackupmanager.lua`, `roadblocks.lua`). Nothing here was run in the game: it is what the code says.

## How a cop pursuit works (the game's own)

- **Two modules.** `felony_getaway.lua` (`Getaway`) is the pursuit where you are the suspect and the cops are AI. `felony_chase.lua`
  (`Chase`) is the one where you are a cop (`settings.chaseMode == "Cop"`) and the suspect is an AI car. They are separate scripts
  with separate callbacks (`started`, `ended`, `busted`, `wrecked`, `escaped`, `allChasersWrecked`, `chaserAdded`, `chaserRemoved`,
  `escapingStarted/Stopped`, `leftChaseArea`).
- **The suspect** is an AI car the suspicious-vehicle manager picked (`StartChaseFromTrafficEvent`). On `started` it gets a random
  route difficulty (`getawayRoutePreference`, 1 to 4: over-cautious, cautious, average, professional) with a desired speed from 25 to 100.
- **Rewards** are the felony HUD value times a time multiplier from how long the pursuit lasted (1 up to 10 after 10 minutes).
  There is no felony level and no willpower threshold in the game's own cop mode.
- **Ending.** Busted (cops stop it), wrecked (damage 1), escaped (the chase area is left or the escape timer runs out),
  all chasers wrecked; `ended` then clears the pursuit's state and the HUD. The suspect is simply gone after an escape, as you saw:
  the scripts have no "lost him" phase, no search and no cooldown, and I found no code that keeps the car.

## Vehicle spawning in a cop pursuit (what you asked)

Four sources of police cars, none of them driven by felony levels:

1. **Cops already in the world.** `FelonyRework_addIdleCopToFelonyChase` (every tick while the chase runs) takes every patrol car
   within the chase radius and makes it a chaser (`FelonyRework_addPatrollerAsChaser`), up to 10 chasers.
2. **Backup the rework spawns** (`FelonyRework_felonyChaseBackupManager`, from 5 s into the chase): one car at a time, 650 m ahead
   of you (2 times in 3, driving towards you) or 650 m behind (1 in 3), through `Spawn.Spawn` and `felony_chase.addChaser`.
   Cooldown 30 to 80 s with 2 or fewer chasers, 45 to 100 s with 3 to 5, 60 to 145 s with 6 or more.
3. **Roadblocks** (`FelonyRework_felonyRoadblocks`): the same script as the suspect mode, 30 to 60 s cooldown. The pre-roll for
   the dispatch answer (`FelonyRework_rbWillBuild`) uses "2 in 3 builds" in a cop pursuit.
4. **The game's own patrol spawning**, left on (`PatrollingVehicleManager`).

Which **model** the backup is: `FelonyRework_backupModel()` = a random entry of the spooled police list, plus the Forza regular
cars from level 1 and the interceptors from level 5, by the pursuit level below. `FelonyRework_unifiedPoolStep` returns at once while
a `Chase` is active, so none of the pool rules made for the suspect mode apply here (Crown Victoria and ASYM leaving at 3, the Forza
regular cars from 3, Cross, the fast-car rule, the 175 mph rule).

## The felony level in a cop pursuit: there is already a counter

`FelonyRework_pursuitLevel()` returns, in a cop pursuit, `min(6, minutes the suspect has been on the run / 4 + 1)` (a level every four minutes: `FelonyRework_copLevelPerMinute` 0.25, wrecks and the route no longer add to it; it was a level a minute) from
`felonyTimer` (started by `FelonyRework_felonyTime`). It does not use willpower. It feeds the backup model and the Corvette rates. It
is not shown anywhere: the HUD counter in a cop pursuit shows the number of chasers (`no_of_cops`), not a level.

**2026-12-27:** the suspect's car sets the level (`FelonyRework_copStep`): 11 to 22 s into the chase it goes to the car's row of
`FelonyRework_takeoverTiers` (its top speed, as the player's car as the suspect), the four minutes a level add to it from there, and
the first backup of that level comes 8 s later whatever the cooldown. The scanner announces the state units and the feds from it.
Simulated (`luacop`), not yet driven.

## What the scanner does not get in a cop pursuit

- No `[Scanner] state`, `unit`, `cutscene` or `stunt` lines: the Lua that prints them runs only for `Getaway`.
- The game prints no model on `chaserAdded` (only the UIDs); the `Chaser joined: model N` line is `felony_getaway.lua`'s.
- Music and chatter are keyed to the suspect's events (spotted, intro, partial escape, cooldown); a cop pursuit has none of them.

## Features: port or not

**Port (they make sense from the cop's seat, with the same lines)**

| Feature | What it takes |
|---|---|
| A pursuit level | Use the existing time counter, or a counter of events (see decisions). Print `[Scanner] level N` from it. |
| Pool rules by level (Forza regular cars from 1, sports from 3, Cross from 4, interceptors from 5) | `backupModel()` applies the same filters as `unifiedPoolStep`, with `FelonyRework_pursuitLevel()`. |
| Units joining and speaking (responding, on scene, aggressive, damaged, wreck, dismissed, per-car voices) | Print `[Scanner] car joined id=.. model=..` from `felony_chase.chaseChasers`, and the wreck line from `chaserRemoved` damage 1. |
| Dispatch backup and roadblock approvals and denials | The decision exists in Lua already (`roadblock outlook`, the backup cooldown); print it. |
| The helicopter and Cross | Both are scanner voices on level numbers; Cross needs the Lua spawn in the chase pool (the `Getaway` code). |
| Idle talk and the radio between pursuits | Unchanged: it already runs outside any pursuit. |
| Nearest-cop lines | Nearest to the suspect instead of to the player. |

**Do not port (suspect-only)**

- Willpower thresholds, fines and "no fine", the repair-to-escape system, garage entry as an escape, partial escape and cooldown,
  the cooldown and escaped music, the spotted sequence and intro timing.
- The 170/175 mph state rule and the 195 mph fast-car rule (they ask what the *player's* car is).
- Wreck repairs (30 % health when you wreck a cop) and the stunt, spin and jump reports.
- The federal takeover chatter in its present form (it comments on the suspect being taken over by the feds): a cop pursuit has no
  takeover; interceptors from level 5 can come as plain backup.

**Needs a decision**

- Whether the cop's own radio addresses the player ("unit N, ...") or the player just listens in.
- What the cop pursuit's music is (the suspect-side themes are written for the one being chased).

## Decisions I need from you

1. **After the suspect escapes.** Options: a dispatch line ("suspect lost, all units stand down") and nothing else; or a short
   search phase where the suspect's car keeps driving away for some seconds before it is removed; or keep the pursuit alive as "lost,
   last seen" until the chasers reach the last position. The game's `escaped` callback already fires `CopFree`.
2. **The level counter.** The time counter exists (1 per minute). Alternatives that do not use willpower: the suspect's damage or top
   speed reached, cops wrecked, the number of chasers, or the sum of a few of them with a decay. Time alone is predictable but
   ignores how the pursuit goes.
3. **Is the level shown?** The HUD counter shows the number of cops now. A level could be shown beside it, or only used silently
   for spawning and chatter.

## More ideas (2026-12-26)

Not covered above; none is built.

- **The suspect drives like its car.** The route band (`getawayRoutePreference`) sets the desired speed and the rubber-band velocities
  whatever the suspect drives; the fast-car flag only moves it up one band, so a Veneno and a Prius flee alike. `topspeeds.lua` has every
  car's top speed: the speeds could follow the suspect's own car and the band set only the skill, reaction and route.
- **Forza cars as suspects.** The suspect is a traffic car, so the traffic mix decides how often a Forza car flees; a cop-mode weight for
  the sports and super cars would make the chases more varied.
- **Suspect tactics.** Ramming when boxed in, braking to make a unit overshoot, cutting through oncoming traffic. The ActiveLifeAI traits
  the bands set (`drivingSkill`, `reactionTime`) are the only knobs known; anything more needs the other personality fields found first.
- **Box in before ramming.** At levels 1-2 the units could follow left/right/behind (the commented `groupTakeDown*` parameters of
  `chaseCopTacticsManager`) and ram only from level 3.
- **Dispatch describes the suspect.** Its maker, model and colour (the garage name tables) and heading, from the cop's own reports
  (unit on scene, description) with dispatch answering: the player's chase rather than a listened-in one (the open radio decision above).
- **Rewards by the suspect's class** and the level reached, and a bonus for a bust without wrecking the suspect.
- **The units' cars get patch 24's torque** like the getaway's units (they are the same police versions).
