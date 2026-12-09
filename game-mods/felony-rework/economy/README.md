# Felony Rework economy (2026-12-09)

Diffs of the edits made to the installed scripts (not applied by `install.cmd`; apply by hand over the files the Felony Rework install leaves):

- `felony_getaway.economy.diff` (`Common/LuaScripts/gamelogic/felony/felony_getaway.lua`): traffic stop fine = willpower / `FelonyRework_fineDivisor` (1000), at most 10000
  (the cap is reached at 10 million willpower); a pursuit pays x `FelonyRework_pursuitPayMultiplier` (5); a bust takes x `FelonyRework_bustedPayMultiplier` (5), both bust paths.
- `felonybackupmanager.economy.diff` (`Common/UserLuaScripts/felonyrework/felonybackupmanager.lua`): the settings above, and a speed-caused takeover raises the felony score
  `FelonyRework_takeoverFraction` (0.5) of the way to the next level: state units 6500 -> 8250, feds 10000 -> 20000.

A pursuit's payout is felony score x the level's multiplier (1.5 to 10) x the pursuit multiplier.
- The takeover delays (`FelonyRework_takeoverDelay` 11 to 18 s for the feds, `FelonyRework_stateDelay` 15 to 22 s for the state units) now count from the start of felony level 1, not from the start of the getaway: the warning phase before it could outlast them, so the takeover came the second the felony began.
- State units come for a car that reaches 190 mph (`FelonyRework_stateMph`), the feds for one that reaches 220 mph (`FAST_MPH` in `topspeeds.py`, written to `topspeeds.lua`): the police cars are faster since patch 12. Cross is not sent until 60 s after the felony reached his level (`FelonyRework_crossWaitSeconds`), so he comes after the feds, not with them.
