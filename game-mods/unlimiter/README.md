# Unlimiter (third party)

DriverSF Traffic Extension / Unlimiter, USER CAP R10, by F3nd3rB3nd3r
(https://github.com/F3nd3rB3nd3r/Driver-SF-Traffic-Extension). Not this project's work; credit and the original are the
author's.

- `DriverSF_Unlimiter_USERCAP_R10_DSF.asi`: our build of R10 with the changes in `INTEGRATION.md` (it runs beside
  DSF Enhanced, which patches some of the same engine limits). The game needs it to load with the converted cars: it
  raises the engine's model slots to 290 (dsfcars.ini `vehicle_slots` stays 35).
- `DriverSF_Unlimiter.ini`: the tested 280-model profile.

`install.cmd` copies both into the game's `plugins` folder (`--no-unlimiter` skips them); `--uninstall` removes them and
puts back any copy that was there before.
