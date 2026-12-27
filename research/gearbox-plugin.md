# A manual gearbox and clutch: what a plugin has to do (2026-12-28, confirmed-static, nothing built)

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
- Without a shift up the torque fades past the redline (`p364`), so there is a limiter already.
- Clutch pedal: hold `+0x8D = 1` and `+0x90` at 1 - pedal after the update. Neutral (lever between gears): the same as the pedal down.
- Open: finding the player's car from the physics pointer (`mod_headlights.cpp is_local_player_driving` finds its GameVehicle), reading the G29's lever
  and pedal beside the game (its buttons 13 to 19 and an axis), what the driver animation and the dash show, and the menu to turn it on.
