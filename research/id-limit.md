# Model IDs past 999 (2026-12-15, research, nothing changed yet)

The ported cars are out of IDs: vanilla takes 150 base IDs below 1000, the full roster 847 (846 cars and one kept ID), 2 are
free. Forza Motorsport 3 (the cars Forza Motorsport 4 did not carry over, about 20, and its race liveries, about 45) needs more.

## Why the limit is 999

A car is three archive entries: its base ID N (kind 0, the full model), N+1000 (kind 1, the interior) and N+2000 (kind 2, the
clean exterior). The game derives the two from N in one place, `FUN_005A7FC0` (upstream `research/car-packages.md`, "LODs"):

```
005a7fca  lea edx, [eax + 0x3e8]      ; N + 1000
005a7fd0  mov [ecx + 8], eax          ; N, a dword
005a7fd3  add eax, 0x7d0              ; N + 2000
005a7fd8  mov word [ecx + 0x10], dx   ; interior ID, a word (0xFFFF: none)
005a7fdc  mov word [ecx + 0x12], ax   ; exterior ID, a word
```

A base ID of 1000 or more would be another car's interior or exterior.

## Other uses of 1000 and 2000 in Driver.exe (none found to be model IDs)

`dsff xref imm 0x3e8 / 0x7d0` (linear sweep), the add/sub/cmp sites read one by one:

- 0x694720: `movzx word - 2000` twice, |a - b| > 20: two model years.
- 0x695e98, 0x6d07d3, 0x785e69: a time plus 2000 ms.
- 0x8f15e2, 0x8f1683: pointer arithmetic (a buffer + 1000).
- 0x4e58be: a value - 1000 clamped at 0x8CA0.
- 0xa29650: min(x, 1000).
- 0x6d7641, 0x6dce09: number formatting (division by 1 000 000, thousands separators).

The sweep is a lead, not proof: a model ID compared with 1000 through a register loaded elsewhere, or a table of 1000 per-model
slots indexed without a constant, would not show. The in-game test below is the proof.

## The plan

1. **Game** (a plugin patch of `FUN_005A7FC0`): kind IDs `N + 1000` and `N + 2000` for N < 1000 as now (the vanilla archive's
   entries and every installed car keep their IDs), `N + 10000` and `N + 20000` for 1000 <= N <= 9999 (11000..19999 and
   21000..29999: no overlap with 1..2999, and below 0x7FFF for the words).
2. **Plugin** (upstream's dsfcars.asi, rebuilt): `mod_archive` packages take IDs up to 9999 and compute the kind IDs as the game
   does (now `id + 1000 * k`); `mod_garage` `kExtMax` 1000 (the garage lists, the sort keys, the save flag bit tables for IDs
   304..999, `g_listed`, `g_over`); `mod_traffic` `kModels` 1000; `mod_hud` is 4096 (enough for now).
3. **Converter and tools**: `clone_vehicle.KIND_OFFSETS` and the `% 1000` base IDs, `car_package.make_bytes` (1..999),
   `car_manager.allocate`, `engine_sound.fresh_ids` (the bank's ID namespace is the spool ID in 10 bits: < 1024; 14 bits for 9999),
   `register.lua` (`SAVE_MAX_ID`, the garage lists), the UPVH hierarchy UID (the spool ID).
4. **In-game test** before any car uses it: one test car at ID 1500 (a copy of an installed car): spawn, garage card, traffic,
   police, save flags (unlocked, owned, driven), replay, a save and reload.

## Blocker

The plugin is built with MSVC (x86) and the Windows SDK (`tools/asi/build.ps1`). Visual Studio 18 Community is installed without
the C++ workload ("Desktop development with C++": MSVC x86/x64 build tools and a Windows 11 SDK).

## Done (2026-12-15)

- Plugin (`tools/asi`, the shipped v0.3.0 sources plus the change): `model_ids.h` (`kind_id`, `model_id_ok`), `h_kind_ids` in place of
  `FUN_005A7FC0` (`[archive] high_ids`, on with `[archive] packages`), the package list takes IDs 1..999 and 3000..9999, the garage, save,
  traffic and HUD tables hold 10000 IDs, the `lua.packages` queries are also answered 0x10000 apart (`k = 3`: high IDs on), capability
  `archive.high_ids`. Offline self-test: `h_kind_ids` gives the bytes `FUN_005A7FC0` gives for IDs -1..999 (the game's own function
  called), N + 10000 * k from 3000, and leaves a locked request alone.
- `car_manager`: IDs 3000..9999 once 1..999 are taken, only with a plugin that has `archive.high_ids`.
- `register.lua`: the wide queries when the plugin has high IDs, save flags up to 9999.
- Builds keep their spool IDs below 1000 (the install gives the model ID: `pkg_set_ids`), so the converter, `clone_vehicle` and the
  engine-sound IDs are unchanged. A source with more cars than a build has IDs is built as a build of its own (as the police cars are).
- In-game test: `out/idlimit/test_install.py install` (backups, the new plugin and register.lua, the BMW M3 E30 copied as
  `forza.fm4.TEST_HighId_3500` at ID 3500); `restore` undoes it.
