# Need for Speed: Hot Pursuit (2010) and Remastered as car sources: feasibility (2026-12-27)

Read from the user's own Steam installs. Confirmed by decoding: the same 14,238-triangle Bentley body comes out of both games, and the renders look right.

- `VEHICLES/VEH_<id>_MS.BIN` is one car: a `bnd2` version 3 bundle, platform 1. Header: magic, version, platform, debug, entry count, entry table (0x30), four
  data block offsets (+24), flags. An entry is 80 bytes: id u64, import hash u64, four uncompressed sizes (low 28 bits), four compressed sizes, four
  offsets, import table offset, type, import count u16, flags, stream. Blocks are zlib.
- Types seen in a car: 0x5 renderable, 0x51 model (LOD distances), 0x1 texture (DXT5), 0x2 material, 0x106 graphics spec (wheels by name).
- Renderable (0x5): mesh count u16 at 0x12, list of mesh offsets at [0x14] (2010, u32) or [0x18] (Remastered, u64). Mesh record as u32 words, 2010: [20]
  index count, [21] index offset, [24] vertex offset, [26] vertex size. Remastered: [7], [24], [32], [34]. Triangle strips, u16, restart 0xFFFF.
- Vertex: position 3 x i16 / 4096 m (DSF's own unit), then normals and half-float UVs. Stride 36 to 60: vertex size // vertex count, down to 4.
- Bumpers are renderables of their own. `SHADERS.BNDL` names the materials (Vehicle_Opaque_PaintGloss_Textured, Vehicle_Glass_*, Vehicle_Wheel_*_Blur, Vehicle_Tyre).
- 134 vehicle ids in 2010, 148 in Remastered. Only in 2010: 383155 (Carbon Motors E7), 172502 (SLR), 172544 (SLR Stirling Moss), 383375 (police SLR).
- `formats/nfs_car.py` reads the 2010 game's cars (all 118, checked). Vertex: position (8 bytes), normal and 0 to 2 tangents (floats), then on the
  car's own meshes 4 bytes of bones and 4 of weights, then a half-float pair a UV set. Bones: byte 2 and 3 with weights 2 and 3 (they add up to
  255) are the deformation's; byte 0 is the **hanging part** the vertex belongs to and weight 0 how far it follows it.
- The graphics spec has two models of the car's own. The second holds what hangs off: on the E7 part 2 rear bumper, 4 boot lid, 6 bonnet, 8 front
  bumper (9 is a small piece on the bonnet's left). Wheels are four named nodes with their places.
- A material's first import is its shader; `SHADERS.BNDL` names it. The cars use 34: `Vehicle_Opaque_PaintGloss_*` is the body paint,
  `*_Livery` has a livery texture as its next import, laid over the paint by UV set 1 (alpha is the mask): a car without its livery is the
  paint alone. `*Emissive*`, `Rearlights` are the lamps, `*_Blur*` the turning wheels'.
- `VEHICLELIST.BUNDLE`: per car the id, string ids of its name, make, drive and engine, then price, hp, redline, year, kg, 2 = racer / 3 = police. The
  strings are `UI/LANGUAGE/0001.BNDL`: ids, then (position, length) pairs, UTF-16. 2010: 96 bytes a car from 0x20.

## The set (the user, 2026-12-27)

A support package like FM3's: only the cars no Forza game here has, as much like the Forza cars as can be (damage, parts that come off, lamps, plates).
Police cars only where there is no racer version; the E7 as a police car and as a civilian one. Euro plates on a car are replaced.

911 Targa 4S 321070, 911 Turbo S Cabriolet 380845, 918 Spyder concept 383432, Boxster Spyder 118196, R8 Spyder 5.2 118984, Continental Supersports
Convertible 1065045, M6 Convertible 172756, Veyron Grand Sport 380071, Zonda Cinque Roadster 380673, DBS Volante 383026, Viper SRT10 Convertible
1065326, Gallardo LP 560-4 Spyder 383249, GranCabrio 380544, Murcielago LP 650-4 Roadster 1065371, 370Z Roadster 380931, SLR 722 172502, XKR 383198,
E7 383155, Police Interceptor Concept 380372; from Remastered the Carrera 4 GTS 1111494. (Not: Crown Victoria, the game has it.)

## Next

1. A source for the converter as fh4.py is one: these meshes as its sections, the shaders as its material roles, the parts as its damage panels.
2. The E7 through it as the pilot, police and civilian; then plates, lamps, handling from the list's figures, engine sound, names, IDs and the installer option.
3. Not looked at: engine sounds (`_EN.BIN`), physics. No cockpit was seen, only the interior visible from outside. Remastered's list and vertices
   differ (112 bytes a car).

## Moving parts (decoded 2026-12-28, `formats/nfs_animation.py`)

- 0xB2 is the car's skeleton: header (offset of the bones, two ends, count), a bone of 32 bytes: place (4 floats, metres, the car's axes), parent,
  sibling, child, number. **A vertex's hanging part is its bone's number.**
- 0xB0 is a set of clips: u16 version 2, u16 count, the clips' offsets at 0x50 (0xB0 in the sets of five). A clip: frames, bones, translation tracks,
  0, bytes a frame of rotations and of translations, 0, size, frames a second; then frames + 1 empty rows of 16 bytes, the translations, a row a bone
  (scale, always 1), a map (bone to translation track, 255 none), and a u32 a bone and frame: the rotation as "smallest three", 10 bits each, 511 = 0.
- Sets of one: a spoiler that rises (its bone behind the middle, not back at its start), or the steering wheel's turn. Sets of two: how a damaged
  car's panels hang. Sets of five (Veyron, SLR): 0 rest to raised, 1 rest to braking, 2 raised to braking, 3 and 4 between the others.
- 45 of the 118 cars have a moving spoiler. Check: the SLR's flap goes to 15 degrees and to 65 as an air brake (the real car: 10 and 65), the
  Veyron's wing, struts and flap close onto each other in every pose (drawn from the side).

## The spike strip, and DSF's props (2026-12-28, static only)

- Hot Pursuit: `SEACREST/GLOBALRESOURCES.BNDL`, models 0x1fb78cf5 and 0x212d3a47 (two textures of one mesh; three LODs, 2030 triangles at the finest):
  15.4 x 1.4 x 0.39 m, along x, on the ground at y 0. Stride 28: position 3 floats, normal, a half-float UV pair. Texture 512 x 512 (0xe0ccf35 / 0x296190d4).
  The lit part (80 triangles, y 0.31 to 0.39) is the blue lamps. (`GLOBALEFFECTS.BNDL` is crash debris.)
- DSF: a prop's UID is in three tables of `Install/san_francisco.dngc`, all under the first chunk `GEGR/NONR`: `MODL` (bounds, LODs), `PROP` (physics),
  `ASRD`. The meshes are in `GEGR/MDXN/DRSP`. The cone 0x26d2f9f935591200 (`roadblocks.lua`): MODL +172016, PROP +10176, ASRD +2800.
- **Dropped by the user 2026-12-28: the cones stay.** Not known: which MDXN mesh a MODL row draws, the PROP row's fields, a turn for `PropSystem.CreateRuntimeProps` (the script gives a position only),
  whether the game takes a changed `GEGR`. Plan: a prop that stands nowhere or hardly anywhere in the city, its rows and mesh written over in place.

## UV sets, lamp maps, patterns (confirmed-static, 2026-12-27)

- UV set 0 is the texture's in a textured shader and the lamp map's in an untextured one (`Glass`, paint); set 1 is the ambient occlusion's. The clear
  covers' lit area by set 0 is 20518 cm2 where such a lamp is and 39 elsewhere over 22 cars; by set 1 1323 and 2419.
- Head lamps are lit through their clear cover's map alone, the lamp bodies behind have no light of their own (`convert/nfs_lamps.py` lays the cover's
  light on what is behind it). `Rearlights_Heightmap`: import 0 is the relief, 1 the lamp map (the LEDs), 4 the colour.
- The lamp map's channels are lamps: green running lights and head lamps, red brakes (yellow: a tail lamp that is both), blue reversing. Every front
  cover of the 22 cars is lit in green alone. There is no indicator in it: amber lamp bodies are taken for those.
- A `_Livery` shader that is no paint lays its colour texture by UV set 2; grilles repeat it there (their colour is flat, the pattern is the alpha).
- A `Greyscale` overlay with a `1Bit` copy in the same place is an emblem drawn twice (cut out, then soft).
- A painted panel (`*_ColourOverride*`) has two colours, in the light and in the shade; the second may be plain black (the black diffusers of the
  Gallardos, the R8's blades): the first says what it is.
- Paints (`game/nfs_paints.py`): in `VEHICLES/VEH_<id>_MS.BIN`, type 0x13 with a first import 0x1C64B (low 24 bits). Linear colours at 0x20 (shade) and
  0x30 (light), the car select's swatch at 0x40, the metal at 0x94. A second colour is on the swatch only: 0xA56CC..D3 two-tone, 0xA56C3..CA striped.
  The game's "custom colour" is no record. How much of either colour the converter takes (`IN_LIGHT`, `WHITE`) is by eye, TODO(fit).
- `GAMEPLAY.BNDL`'s car record holds the logo and the nameplate (+0x38; the R8 Spyder's is 0, also in Remastered).
- A borrowed Forza cockpit needs its Forza car's `digitalgauge` folder too (`SceneInputs.dash_folder`): without it a display in the dash samples the
  cockpit's texture and shows pieces of its gauges.

## Back in (2026-12-29; on hold from 2026-12-27)

- **Damage**: the fixes of 2026-12-28 for the Forza cars were what they lacked. At full damage the front moves 18 to 46 cm (0 to 13 before; Forza's
  cars 11 to 55), no seam of the 23 parts by more than 2 cm.
- **Mirrors**: a borrowed cockpit brings its car's outer mirrors (`mirrorL`, `mirrorR`), and the body has its own: from the seat both stood there, on the
  Veyron and the Gallardos side by side. The cockpit's are left out (`NOT_BORROWED`, with its bonnet since), as the 918, which borrows none, always was.
- **Gaps beside the pillar** (from the seat, open cars): not the coupe's seals, as first thought, but the car's own outer strips with the lining missing.
  The lining is in Hot Pursuit's cabin mesh (`interior`), and the shell leaves out every section the cockpit has by name. `_frame_lining` gives it to the body.
- **R8 Spyder's blades**: no fault. Both paint materials of its flank (0x37886a78, 0xd9b5bf70) have no colour of their own, so it is all body colour.
- What looks pale at the foot of a pillar in a render from outside is the car's own: the R8's silver frame, the Bentley's quarter window, gloss black in the sun.
- The holes low in the 911s' passenger door: `visible_triangles` took Forza's `badge` overlays for solid and left the panel behind them out (Forza's 997 has them too).
  The upright piece at the Bentley's mirror was the coupe's seal (`_roofless`, CORNER_UP).

## The R8 Spyder's bumper, and the windscreen from the seat (2026-12-29)

- `Spec.forza_bumper` (`convert/nfs_bumper.py`): the cabin car's `bumperFa`, moved as its cockpit is (`cabin_shift`). Both noses are then 0.93 m from
  the middle, 0.11 to 0.56 m high and end at z -2.27. Its parts are nearly all one texel each: they become flat colours of the sheet, the rest cut-outs.
  Colours are the trim shaders' (`trims.settings`, forza-materials.md). The mesh is `grille1_alpha.xds`, as Forza binds it: twice the diamonds of the
  `grille1_s_LOD0.xds` that `grilles.py` uses.
- `Spec.dark_frame`: the moulding round the glass is material 0x50a6ecf6, bright; it takes the gloss black of the panels beside it (0xc311fc39). The user's wish.
- `_roofless` leaves out every window of the closed car, and the shell leaves out each section the cockpit has by name: an open car had no windscreen from
  the seat. `cabin` puts the car's own in its place.

## Checking a cockpit against the outside model (the user's idea, 2026-12-29)

Both models from the driver's eye, five views (the head turns 45 degrees left, 35 to 37 right): where the outside model is solid and the cockpit shows
sky is a hole, the other way round a leftover. Seats and inside mirrors differ in every car with a borrowed cockpit. It found the missing bonnets
(`NOT_BORROWED`). Open: the 918 beside the driver's feet (Hot Pursuit has no inner panel there, only backs of the bodywork), the Boxster Spyder at the
driver's mirror corner, the Zonda along the passenger's door top.

## The E7's cabin, and the dials of the two cars that keep their own (2026-12-29)

- Hot Pursuit's cabins of the E7 and the 918 follow the real ones (the user's photographs); cockpits of the Taurus, Charger, Carrera GT and Panamera were tried
  and make other cars of them. Their instruments are lit, textured parts among the bodywork's (`Emissive`), which has one flat colour from the seat:
  `_dials_inside` adds those round the steering wheel to the cockpit. The needles are part of the picture and stand still.
- `Spec.wheel` (`convert/nfs_wheel.py`): the Maserati GranTurismo S's wheel (the user's idea) for the E7's, 37.1 against 37.5 cm. Its parts are told apart by
  Forza's material names; which of them are the silver V is by eye, from the photograph.
- Horizon 2 on Xbox One: single car zips open with the FH4 reader (`convert/fh4.py`), without the shared `cars/_library` (materials, textures). The Huracan
  has 240,000 triangles outside against 22,500 on Xbox 360, the same shape; the cockpit 96,000 against 68,000, nearly the same to the eye.
