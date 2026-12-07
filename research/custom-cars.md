# Custom cars (built by `install --super-snakes`: the stripes, badges, name, engine, mass, top speed and, for Jack's, the white body; the rest still previews)

Two cars built on the FM4 Ford Shelby GT500 (2010, `FOR_ShelbyGT500_10`), each with its own model ID (the build's IDs are
full: free them first, see the car manager's `ids`). The build has no mechanism for a derived car yet.

## Shelby GT500 Super Snake
Badging (built, not installed): `convert/super_snake.py` takes the stock cobras off (grille, fenders, boot lid) and builds the Super Snake's from
`assets/stripe_text/badge_*.png` as textured pieces: the art is written into the one free pocket (352 x 264 texels) of the car's 2048 `nodamage` atlas
(`patch_atlas`, from `forza_materials.AtlasCache`), each badge is 37 to 150 triangles along its outline (LODs 1 and 2), readable lettering. The boot lid's stock round badge (311 triangles of relief: ring, dish, cobra; no cobra artwork in any of the car's textures or `Shared.zip`) stays and only its black face gets the art on top (a flat disc above the relief); the grille and fender cobras are replaced (the Super Snake's are wider and shorter). The SFPD GT500 (2010) uses it in
the police build (`conversion.py`); the civilian Super Snake and Jack's car are to call the same function (`super_snake.applies`). No stripes: a
police build has none.
The 2010 GT500 with a side stripe change ("GT 500 Super Snake" lettering, built like the Z28's side lettering) and 750 hp
(the base car's 550 hp: torque x1.36, then the handling fit's top speed check; not measured yet). About 20 lb (9 kg) heavier than the GT500. Top speed 211 mph (NFS: 200 at 725 hp), its own governor, not the GT500's 198.

## Jack Rourke's GT500 Super Snake (NFS)
Faster and a little grippier than the Super Snake: 850 hp (torque x1.545 on the GT500's 550 hp; was planned at 825), tyre grip
a little above the Super Snake's (the grip is for a driving test to set). Top speed about 235 mph, its own governor. Mass: 40 lb (18 kg) heavier than the GT500, 20 lb more than the Super Snake (the 850 hp stays). White body, dark-grey stripes over roof, hood and boot, side text (reference: `jackgt500 8.png`), black front panel.
Parts, from the GT500's own model file (the converter drops these variants, `forza2dsf.vanilla_sections`):

| Part | Variant | Section | Note |
|---|---|---|---|
| Front bumper | stock | `bumperFa` | |
| Rear bumper | stock | `bumperRa` | |
| Hood | Ford street hood | `hoodd` | the Ford option (level 1, maker 167) of the hood table |
| Rear wing | Roush | `wingf` | wing table in order: b Ford, d Saleen, f Roush, race FM4: `wingb` is the Ford one (the "extended lip") |
| Side skirts | the upgraded pair | `skirtLb`, `skirtRb` | thin rocker blades, 92 triangles each |
| Wheels | TSW Hockenheim R, rims black | `Media/wheels/TSW_Hockenheim_R.zip` (FM4 disc 1) | |

The variant letters follow the upgrade tables' sequence (`List_UpgradeCarBody*`, car body 1185000): bumpers b Ford, c and d Roush,
f Saleen, race FM4; hoods d Ford, CIrace and PSrace FM4. Fender flares, a lowered body and a new splitter are not in the data.
Plate: the normal DSF plate (plates.py), no custom "NEED FOR SPEED" plate. Always white, never another paint. Livery from the photographs: previews in `tools/snake_previews.py`, design in `stripe_text.py` (`jack_3d`).
Contact sheets of the wheels and the parts: rendered by a scratch script (flat grey, geometry only).
