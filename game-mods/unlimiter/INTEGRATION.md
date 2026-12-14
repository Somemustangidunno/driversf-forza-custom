# Unlimiter R10 + DSF Enhanced + dsfcars

Source: F3nd3rB3nd3r/Driver-SF-Traffic-Extension (R10), built here with clang-cl (build.py; the project is MSVC-only,
the two replay bridge files got single-block inline asm). Boot-tested with the game's other plugins.

Why the stock build refused to start (DSFV29s_INDEXED_START baselineStartupRefused, then exit 0x29C1/0x29D1):
dsf_enhanced.asi (game root) already raises the same engine limits at the same instructions:
hash arena (ResourceArenaExtraNodes), pending resource collection (PendingResourceReferences), release list
(ResourceReleaseListEntries). The Unlimiter only patches untouched stock bytes, so it refused.

Changes to the source (ext/src):
 - InstallHashArenaHook: leave the allocator alone when its site is already a jump (dsf_enhanced's).
 - InstallResourceCollection: same when a site no longer holds the stock value (g_foreignResourceCollection).
 - CleanupInstall: same for the release list (g_foreignCleanup, status 1 without hooks).
 - Readable(): the range may span several regions (copy-on-write pages written by another plugin split them).
 - IndexedCold(): reports which check failed.
 - V29sReplayClientBridges.inc / V29sReplayReadBridges.inc: labels inside one __asm block (clang-cl).
Setup: plugins\DriverSF_Unlimiter_USERCAP_R10_DSF.asi + plugins\DriverSF_Unlimiter.ini (Expanded280), and
plugins\dsfcars.ini vehicle_slots=35 (the Unlimiter patches the graphics slot count itself: it needs the stock 35).
Logs: %TEMP%\DSFV29s_usercap_r10_<pid>.log; boottest.ps1 starts the game, waits, prints the log and kills it.
