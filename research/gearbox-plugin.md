# A manual gearbox and clutch: `tools/asi/src/mod_gearbox.cpp` (confirmed-static; self-tested on the game's own code, not driven yet)

Driver.exe 1.04. The gearbox of a car is at vehicle physics `edi + 0xE0` (call site `0x8BF2B4` of `FUN_008C3CF0`, the per-step update, 0.04 s).

| Offset | What |
|---|---|
| `+0x04`, `+0x08` | idle and redline rpm |
| `+0x0C` | number of forward gears |
| `+0x10 + 4 * gear` | gear ratios, 0 = reverse |
| `+0x2C` | reverse allowed |
| `+0x6C`, `+0x70` | how fast the clutch opens and closes per step |
| `+0x74` | shift time in steps; copied to `+0xB4`, the running timer |
| `+0x8D` | clutch opening (byte) |
| `+0x90` | clutch, 0 open to 1 closed |
| `+0x94` | engine rpm |
| `+0x98` | gear: 0 reverse, 1 to 6 |
| `+0xA0` | throttle after the gearbox's own cuts |
| `+0xC4` | a shift is running (byte) |

- The automatic gearbox is one function, `FUN_008C2F00` (`ret 0x18`), called once, at `0x8C404B`. A shift there is: `+0xB4 = +0x74; +0xC4 = 1; +0x8D = 1;
  +0x98 = gear`. Reverse is chosen in its tail (`0x8C33D1`). A manual gearbox replaces this call for the player's car and does the same with the lever's gear.
- While a shift runs (`+0xC4`), `0x8C3DBD` to `0x8C3E60` moves the gear up or down until the rpm fits: a wrong downshift cannot over-rev the engine.
- `FUN_008C2F00`'s shift points (confirmed-static): with x = the throttle, up when rpm > redline x lerp(`+0x34`, `+0x3C`, x), or when the next gear pulls 5% harder; not
  when the next gear would turn under 1.1 x redline x lerp(`+0x30`, `+0x38`, x); down when the lower gear would turn under that lerp x redline and pulls 5% harder.
  They are p184, p183, p185, p186. A live Veyron has 0.85, 0.95, 0.85, 0.99: hardly any difference between a light and a floored pedal. `[gearbox] comfort` shifts the
  player's automatics, DCTs and AMTs in D on a line of its own below 95% pedal (chosen, no maker's chart found; measured on the engine's code: 0.38, 0.48, 0.61, 0.76 of
  the redline at pedal 0.2, 0.4, 0.6, 0.8; at 72 km/h fifth gear where the game's own holds first).
- Without a shift up the torque fades past the redline (`p364`), so there is a limiter already.
- Clutch pedal: hold `+0x8D = 1` and `+0x90` at 1 - pedal after the update. Neutral (lever between gears): the same as the pedal down.
- The player's car: GameVehicle `+0x53C` -> `+8` (body) -> `+0x1150` = physics P; P `+0x1274` is the body again. Model ID: GameVehicle `+0x5B4` -> `+0x4850` -> `+0x14`.
- Pedals: `FUN_008BC6E0(P, S)`, called once at `0x8C0EFC`, turns the accelerator (`P+0xC8`) and the brake (`P+0xCC`) into a signed drive (`S+0xD8`) and
  a brake (`S+0xDC`). At a standstill the brake becomes reverse there, so neutral and a lever's reverse need this call as well.
  With no pedal pressed (under 0.1) and under 1 m/s it returns drive 0 and brake 1 (`0x8BC99E`): that is what holds a parked car still. The plugin wrote the
  pedal's 0 over it until 2026-12-27, and manual cars trembled when parked (confirmed-static; the drive in the game is open).
- E holds six forward ratios (`+0x14` to `+0x28`; `+0x2C` is the next field). `handling.dsf_gearbox` keeps a 7- or 8-speed car's first five and its top gear.
  The plugin puts the others back for the player's car by changing the sixth ratio; `tools/gearbox_ratios.py` writes them into `dsfcars-gearbox.txt`.
- The wheel is read through winmm on a thread of its own. Which axis is the clutch differs per driver setting: `tools/wheel_setup.py` asks for the pedal once.
- `GameVehicleResource.applyImpulseAtPoint({gameVehicle, Impulse, Point})` takes both vectors in the car's own axes (w 0 and 1) and is Havok's point impulse
  (`0x8D0E80` -> `0x880240` -> `0xBD15C0`): the spike strips' spin.
