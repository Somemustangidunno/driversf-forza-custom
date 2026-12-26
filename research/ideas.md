# Ideas

Things that are not done, kept so they are not lost. Nothing here is in the builds.

- **Transmission whine on race cars.** A tone at 0.3 Hz per rpm (the mesh pitch of an 18-tooth gear) and its octave, mixed into the loops of the
  engine's set A (`engine_sound.WHINE`; `engine_sound convert --car ... --whine` renders a preview). Wanted for race cars first
  (Forza's race body families, `host_select.forza_info(...).body == "race"`: 86 of the 828 car entries), and for upgraded cars if the mod
  gets an upgrade system. Open: Forza's real recordings are in the shared `Transmissions.fsb` bank (FM4 has helix and straight-cut whine
  loops at several rpm, FH1 three); which loop belongs to which car is not worked out. The mixed tone has not been heard in the game.
- **Electric motor sound: done 2026-12-27** (Forza's ElectricEngine recordings, `electric_sound.py`; not heard in the game).

## Tone-on-tone stripes (parked; see research/livery-next.md: a colour per paint covers it)
A stripe that is a lighter or darker shade of the body colour, for cars whose Forza stripes are tone-on-tone. The shared
paint material draws red x lerp(1, palette, blue): a texel with blue = 255 and a red above or below the body's own grey
would give a shade of the palette colour that follows the garage colour. Needs an in-game test (does the game recolour
the stripe texel like the body, how the light and dark shades read) before any car uses it. Neutral stripes (white,
black, greys) and coloured ones (flat swatch) are what is built now (stripes.STRIPE_GREYS).

## Model nameplates with the car's own design: done upstream (#139, #1191)
The car's own model logo from Forza where there is one, otherwise the Forza game's own font.

## Sun banner with its lettering: done (glass.banner_strip draws the car's own artwork; seen in renders 2026-12-27)

## Damaged mirrors (not done)
The host's mirror panel records have no hinge (role 40/41: hinge -1, crush 0.001): a mirror moves only with the record it hangs under (the door,
which swings, or the chassis: `DamagePlan._remount_mirrors`) and as debris. Their rigid body's centre (the pivot the debris turns on) is mapped
from the host mirror's box to the Forza mirror's by relative position (`patch_upvh`), not to the mirror's foot. A mirror that floats beside the
body after a hit is a mirror whose centre is off its foot: put the centre at the foot (the base `_split_mirror_bases` finds). Needs a list of the
cars that show it.
