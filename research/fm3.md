# Forza Motorsport 3 (Ultimate Collection) as a source

Started 2026-12-16. The aim: the FM3 cars Forza Motorsport 4 did not carry over, and their race liveries (model IDs past 999:
`research/id-limit.md`).

## The discs

- **Disc 1** (title 4D53084D): `Media/Cars/<MEDIA>.zip`, 311 cars, the same media names and zip layout as FM4. 255 are installed
  already (from FM4, FH1, FH2); 56 are not (`out/fm3/fm3_disc1_new.txt`: the NASCAR stock cars, the Audi A4 and Mercedes C-Class
  DTM cars, the Ferrari 550 Maranello GTS, the 997 GT2, 986 Boxster S, Cayman S, Cayenne, Aveo5, Cobalt, X5, Solstice,
  GranTurismo, the 2009 V8 Supercars, race liveries; `NUL_Car_00` is a placeholder; four `IE` cars to identify).
  `Media/DB/gamedb.slt`, `Media/Audio/cars/*.fsb` (380), `Media/Wheels/*.zip` (390), as FM4's.
- **Disc 2**: 8 STFS packages (`Content/0000000000000000/4D53084D/00000002/`, marketplace content type 2), `Media/DLCZips/*.zip`
  inside, as FM4's disc 2 packs: American, European and Asian Car Packs (disc 2's cars), Forza Ultimate Car Packs 1..3 (the DLC the
  Ultimate Collection carries), two track packs.

## The models (`src/dsfforza/formats/carbin.py`)

File TypeId 1, section version 2 (as FM4). Worked out against the same cars' FM4 files (the Murcielago LP640: positions within
0.05..0.6 mm of FM4's, the same section names but FM4's two body vents, the same LODs 1..5 with the same index counts):

- 8 bytes, not 12, between the section's u16 table and its name;
- 40-byte vertices: f16 x,y,z,s (position = xyz * s, remapped into the section box as the other games'), f16 uv0[2], f16 uv1[2],
  u32 normal 11:11:10 signed (x in the low bits; within 0.001 of FM4's), 20 bytes not read (tangents?);
- brake rotors and calipers: 16-byte vertices (f16 x,y,z,s, f16 uv0, u32 normal), the box all zeros: positions in metres as they are;
- a subsection is 9 bytes, then its name; no UV transform floats (the UVs are atlas UVs);
- no LOD0 pool in the main carbin (`_lod0.carbin` holds it) and no section tail; a 24-byte footer as FM4's.

All carbins of the Cayman S parse (body 4.54 m, rotors 0.35 m); 160 FM4/FH1 files parse as before.

- wheels (`wheel.carbin`): 44-byte vertices, the brake parts' 16 bytes then 28 more (two more 11:11:10 words among them).

## The pipeline (2026-12-16)

- FM3 is a source game: `forza_roster.TITLES` 4D53084D, `@fm3`, last in `GAME_PREFERENCE` (a car FM4, FH1 or FH2 has comes from
  them); the disc 2 packs are read as FM4's (`package_sources`). `out/db/fm3_gamedb.slt` (`dsff game_data prepare`).
- The roster: 114 cars only FM3 has, 23 of them installed already from FM4's DLC: **91 new** (`tools/batches/fm3.txt`): 55 disc 1,
  26 disc 2 packs, 10 Ultimate packs.
- Engine sound: FM3's banks are FSB3 (`forza_audio.parse_fsb`: the 24-byte bank header), the rest as FM4's.
- Race liveries: FM3's gamedb has `HasLivery`, not `HasRaceLivery` (`livery.race_livery`).
- Hosts: FM3 calls the Cayman S a hatch, which ranked the AMC Pacer first: pinned to the RUF RK (`host_select.HOST_FOR`).
- Top speeds (Felony Rework's state/federal rule, `topspeeds.lua`): from the build's reports, as the other cars'; `topspeeds.write`
  takes several builds (main, police, FM3).
- First batch (`out/fm3/batch3`): Cayman S 171 mph, Audi R10 208 mph (Joest #8 livery), R15 Ultimate 209 mph (Forza livery), lint ok,
  Forza sound 3 of 3.

- Duplicates (`dsff duplicates`, `src/dsfforza/build/duplicates.py`): the localised names alike, then the files or the body
  atlas. Only FM3's four "IE" cars (pre-tuned copies, the same model files) are the same car in the same livery; left out of the list.
- Stock wheels: 33 FM3 cars (and about 50 FM4/FH1 race cars) have no wheel archive of their own; `port_car.extract_wheel` takes the one
  their gamedb row names (List_Wheels), from their own pack or where that car comes from.
- Build `out/build-fm3b`: 87 cars, 0 failed, Forza sound 87 of 87. Three sound bank IDs met an installed car's by chance (HOL_2,
  HOL_33, MER_CClassTouring): rebuilt alone under spool IDs 922..924 (`out/fm3/install_fm3.py` takes those).
- Installed 2026-12-16 at model IDs 3000..3086 (`out/fm3/install_fm3.py install out/build-fm3b`, backups in out/fm3/game-backup);
  top speeds from the main, police and FM3 builds (856 cars).

## Next

1. In-game check (garage, driving, sound, liveries, the IDs past 999 at scale).
2. The installer: an FM3 build beside the police one (`install.py build_police` as the model), the spool IDs kept off the installed
   cars' sound bank namespaces.
3. The main build's ~50 race cars without their stock wheels: rebuilt with the next update.
