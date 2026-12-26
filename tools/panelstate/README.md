# dsf_panelstate.asi

Gives Lua the state of a car's panels and wheels (the game's Lua can only change them). Background and the addresses: `research/panel-state.md`.

    python tools/panelstate/build.py        # needs LLVM (clang-cl, lld-link, llvm-ar) in C:\Program Files\LLVM
    copy tools\panelstate\dsf_panelstate.asi "<game>\plugins\"      (game closed)

Four functions of `GameVehicleResource` that no script uses are taken over when the game starts (the log, `plugins\dsf_panelstate.log`, says
whether the stock entries were found): `getPanelState(gameVehicle)`, `getPanelStateSim(gameVehicle)`, `getWheelState(gameVehicle)`, `getPanelRecord(gameVehicle)`. Their return values
are in `panelstate.cpp`. The felony rework's probe (`FelonyRework_panelProbe`, felonybackupmanager.lua) prints them to `Driver.log` as `[Scanner] panels ...`
while a pursuit runs. Delete the .asi to remove it.

Not tested in the game: whether the masks mean what the binary says, and which of the two objects holds the state a pursuit changes.
