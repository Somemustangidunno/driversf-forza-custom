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
- Not looked at: engine sounds (`_EN.BIN`), physics (`_AT`/attributes in `_MS`), which id is which car (`VEHICLELIST.BUNDLE`, names in `UI/LANGUAGE/0001.BNDL`),
  the police cars' lightbars and liveries. No cockpit was seen, only the interior visible from outside.
