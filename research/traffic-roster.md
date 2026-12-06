# Which cars can be traffic (and so suspects): what is known (2026-12-06)

- The game loads as traffic only the models in the traffic request lists, which `media/san_franciscoAI.fchunk` (a CHNK with one `AIRT` blob of
  4.4 MB) holds as runs of little-endian u16 model IDs, sorted, one run per traffic setting / frequency / region (for example the 18 IDs
  124 128 144 148 167 170 176 179 185 231 251 258 272 281 286 287 291 298 at offset 2626814, repeated, with variants of 20 and 27 IDs
  beside them). The Unlimiter's log shows the same 18 as the native roster of frequency 0 (`GENERIC_EVENT ... originalCount=18
  effectiveCount=18`, `%TEMP%\DSFV29s_parked150_<pid>.log`).
- The Unlimiter (installed, RequestCapacity 280, `RosterSource=AssetWeights`) widens what the engine can *request*; it adds only models
  that the AI file's probability tables give a positive weight. Our Forza cars are in no table, so the roster stays at 18.
- dsfcars adds the Forza cars to the interesting-vehicle regions (`SetInterestingVehicleRegions`, 408 entries in 17 regions). Being in
  a region's list does not load the model: the world held only 5 to 6 civilian models during the pursuits of 2026-12-06.
- The cop-mode suspect is picked by the engine's SuspiciousVehicleManager; Lua gets `felony_suspiciousVehicleManager.startFelony`.
  register.lua logs `suspect: model N (a Forza car)` and, once, one line per interesting region with its most listed IDs.

Next: decode the AIRT file's table layout (counts, offsets, weights), then add the Forza IDs to the lists with positive weights.
