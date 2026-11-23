# Changelog

The SFPD edition, patch by patch (`tools/batches/patchlogs/` holds each patch's full notes and the cars it rebuilds).

## Unreleased (patch 6, on upstream v0.3.0)

Rear wings stay fixed on every Forza car (`ACTIVE_SPOILER_CARS` in `convert/damage/plan.py` is empty): the host's spoiler hinge only rotates, the real active wings rise and tilt, and their keyframes (`car_animations_*.gr2`) cannot be read. Rebuild the 997 Turbo, Veyron, LP700-4 and the other cars with wings to apply it. Scanner game lines: collision, escaping, roadblock distance and cutscene flag (`game-mods/felony-rework`).

Police agencies: the regular cars are California Highway Patrol cars (the badge drawn in `convert/police_agency.py`), the interceptors FBI cars (black, a blue stripe laid on the body with a silver line, "PURSUIT" / "HWY CMD" / "C790" lettering, slicktop lights inside the glass instead of a roof bar); the Raptor and the Corvette Stingray stay SFPD. `--sfpd-only` keeps the SFPD livery on all of them. Ram bar (the Charger cop's) on the Challenger and the Shelby GT500 (2010); the Volvo S60 has none.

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
