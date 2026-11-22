# dsf_replayguard

A tiny `.asi` plugin that guards three null-pointer crashes of Driver: San Francisco 1.04 (`Driver.exe`, base 0x400000)
found while testing a game full of ported cars:

| Site | What it guards |
|---|---|
| `0x749aa8` | the replay recorder reads a record whose owner pointer is null: the record is skipped |
| `0x74af09` | the recorder's bucket list ends before the entry is found: the entry is left alone |
| `0x47b1d6` | a vehicle query for a vehicle that has been wrecked or removed: zero outputs, return |

Each site's original bytes are checked first; a different `Driver.exe` is left untouched. It writes
`plugins/dsf_replayguard.log` (what it installed, and a "guard fired" line each time one caught something).

Build (needs LLVM's `clang-cl` and `lld-link`, no Windows SDK): `python build.py`, then copy `dsf_replayguard.asi` to
the game's `plugins` folder. The three guards' machine code is written by hand in `guard.cpp`.
