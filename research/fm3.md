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

## Next

1. The roster: FM3 as a game (`forza_roster.TITLES`/`DLC_TITLES` 4D53084D, the `@fm3` suffix, `GAME_PREFERENCE` after FM4, FH1,
   FH2), as FH2 was added (about 20 places).
2. FM3's gamedb.slt against FM4's schema (host choice, handling, paints, stripes read it).
3. A first car end to end (the Cayman S), then the 56.
4. Their own build (spool IDs below 1000), installed at model IDs from 3000.
