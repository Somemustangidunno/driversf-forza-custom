# Roadblock cars by id

Edits to the installed Felony Rework scripts (apply by hand, like economy/): `roadblocks.lua` logs `[Scanner] roadblock car id=ID model=N` for every car it builds;
`FelonyRework_roadblockCars` (felonybackupmanager.lua) lists all of them, not only the last of each call. dsf-scanner reads the lines and treats a hit on one of those ids as the roadblock hit.
