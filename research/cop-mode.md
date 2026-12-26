# Cop mode: ideas

The game's own cop mode is `Common/LuaScripts/gamelogic/felony/felony_chase.lua` (the player is a cop, an AI car is the suspect; the
Felony Rework patches it). What it does now: the suspect's driving is one of four bands picked by `getawayRoutePreference` (route preset,
skill, reaction, desired speed 25-34 up to 70-100), the fast-car flag (`felony_rework.getawayFastVehicle`) only moves it up a band; the AI
cops that join (`chaseChasers`) attack in waves and hold back in between (`FelonyRework_chaseTuning` by level, `chaseCopTacticsManager`);
the suspect is busted when slow and near a chaser (`evaderManager`). The scanner knows the mode (`Director.cop_mode`: no warning phase,
the suspect is the AI car). Nothing here is built; each needs an in-game look first.

## The suspect

- **Driving from the car itself.** The band comes from the route preference, not from what the suspect drives: a Veneno and a Prius flee
  alike. `topspeeds.lua` already has every car's top speed (the felony rework's fast-car rule reads it): the desired speed and the
  rubber-band velocities could follow the suspect's own top speed and the band only set the skill and the route.
- **Forza cars as suspects.** The suspects are traffic cars, so the traffic mix (`dsfcars` `trafficMix`) decides how often a Forza car
  is the one fleeing: a cop-mode weight for the sports and super cars would make the chases more varied.
- **Suspect tactics.** Ramming the player when boxed in, cutting through oncoming traffic, braking hard to make a unit overshoot; the
  ActiveLifeAI traits the bands set (`drivingSkill`, `reactionTime`) are the knobs that exist; anything more needs the AI's other
  personality fields found first.
- **Losing the suspect.** Now the chase only ends with a bust, a wreck or the suspect getting out of range. A search phase (the suspect
  out of sight: the units fan out, the helicopter at felony 3 and up, as in the player's own getaway) would make it closer to the other side.

## The units with the player

- **Backup on request.** The player asks for backup (a key), the scanner says it (`backupontheway` / `denybackup`, already in the chatter),
  and units are dealt from the same felony-level pool as in a getaway.
- **Roadblocks ahead of the suspect.** `roadblocks.lua` places them for the player's getaway; the same code with the suspect's position
  and heading would put them on its route at felony 3 and up (and spike strips, if they come back: `todo.md`).
- **Tactics that follow the level.** The waves (`FelonyRework_chaseTuning`) hold back less at higher levels; the units could box the
  suspect in at levels 1-2 (follow left/right/behind: the commented `groupTakeDown*` parameters) and ram only from level 3.
- **The units' own cars.** The AI cops in cop mode could come from the Forza police pool by level, as in a getaway (the police deal),
  and get the same torque as the getaway's units (patch 24).

## The radio

- **The player is a unit.** The scanner's cop-mode lines are the getaway's: in cop mode the player's own reports (unit on scene,
  suspect description, heading) and dispatch's answers to them would make it the player's chase. Dispatch could give the suspect's car
  (its maker and model from the garage name tables) and colour.
- **The suspect's direction.** "Heading north on ..." needs a street name or at least the compass heading (the state line has the
  heading already).

## Rewards

- Willpower by the suspect's class and the felony level reached, and a bonus for a bust without wrecking the suspect.
