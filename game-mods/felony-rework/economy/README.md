# Felony Rework economy and pursuit tuning (2026-12-09 to 12-10)

What the patches in `../patches/` set (they are applied by `install.cmd --police --felony-patches`; this page says what the numbers are; the files named are the ones the patches change):

- `felony_getaway.lua` (`Common/LuaScripts/gamelogic/felony/felony_getaway.lua`): traffic stop fine = willpower / `FelonyRework_fineDivisor` (1000), at most 10000
  (the cap is reached at 10 million willpower); a pursuit pays x `FelonyRework_pursuitPayMultiplier` (5); a bust takes x `FelonyRework_bustedPayMultiplier` (5), both bust paths.
- `felonybackupmanager.lua` (`Common/UserLuaScripts/felonyrework/felonybackupmanager.lua`): the settings above, and a speed-caused takeover raises the felony score
  `FelonyRework_takeoverFraction` (0.5) of the way to the next level: state units 6500 -> 8250, feds 10000 -> 20000.

A pursuit's payout is felony score x the level's multiplier (1.5 to 10) x the pursuit multiplier.
- The takeover delays (`FelonyRework_takeoverDelay` 11 to 18 s for the feds, `FelonyRework_stateDelay` 15 to 22 s for the state units) now count from the start of felony level 1, not from the start of the getaway: the warning phase before it could outlast them, so the takeover came the second the felony began.
- State units come for a car that reaches 190 mph (`FelonyRework_stateMph`), the feds for one that reaches 220 mph (`FAST_MPH` in `topspeeds.py`, written to `topspeeds.lua`): the police cars are faster since patch 12. Cross is not sent until 60 s after the felony reached his level (`FelonyRework_crossWaitSeconds`), so he comes after the feds, not with them.

## Chasers' hold-back (patch 12 follow-up; `felony_getaway.lua`)

When you are the suspect the chasers alternate an attack wave and a follow phase. Per felony level:

| Level | Attack wave | Cooldown (follow phase) | Follow distance, attack | Follow distance, follow phase |
|---|---|---|---|---|
| 1 | none | none | 8 m | 20 m |
| 2 | 30 s | 25 to 50 s | 6 m | 14 m |
| 3 | 45 s | 16 to 36 s | 4 m | 10 m |
| 4 | 60 s | 14 to 22 s | 3 m | 8 m |
| 5 | 90 s | 8 to 15 s | 2 m | 6 m |
| 6 | 120 s | 4 to 8 s | 2 m | 5 m |

Before: attack 0/35/45/45/60/60 s, cooldown 9999/30-60/20-45/20-30/10-20/5-10 s, attack distance 20/15/10/10/5/5 m, follow phase 35 m at every level.
Damaged units (60% damage or more) and heavy vehicles follow half as far again (`FelonyRework_followDistance(true)`).

## Escapes pay in two parts

The escape itself pays `FelonyRework_partialEscapeShare` (0.5) of the chase's payout (felony score x level multiplier x `FelonyRework_pursuitPayMultiplier`);
repairing the car, or a garage visit ("fully escaped"), pays `FelonyRework_fullEscapeBonus` (1.5) times that payout on top: 2x the old escape payout in all.
Spotted again before the repair: the escape is undone and the part it paid is taken back (the undo used the unmultiplied payout until now: the x5 stayed).
- `[Patrol] cops in the world: game's own N (...), Forza M (...)` is logged outside pursuits (felonybackupmanager.lua, FelonyRework_policeDrivers): the police cars the script knows of, to see whether the Forza street patrols are ever out there.
- The `[Scanner] state` line carries `chaserspeed=` (m/s: the fastest chaser) next to `speed=` (the suspect), to see whether the units top out at some speed. (The units were held at 70 m/s by the engine until `install.cmd --uncap-speed`.)

## Cop mode: the felony level

Playing as a cop, the pursuit level (it picks the backup cars and the Corvette rates) goes up one level every four minutes the suspect has been on the run, to 6: `FelonyRework_copLevelPerMinute = 0.25` in `felonybackupmanager.lua`; wrecked chasers and the suspect's route no longer add to it (`FelonyRework_copLevelPerWreck`, `FelonyRework_copRouteBonus` are 0). The level never goes down during a pursuit.
