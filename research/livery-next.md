# Liveries and stripes on upstream v1.0.2: what is possible now (2026-12-27)

Upstream draws a car's own artwork with a shader of its own (`FORZA_Decal`, decal_shaders.py, injected by dsfcars.asi): the car's `nodamage`
texture over the live garage paint, `lerp(paint, texture, alpha)`. The old rule "DSF samples a shared texture, so it cannot draw a mask"
(stripes.py) no longer holds.

## A stripe colour per paint (built 2026-12-27, see the last section)
- The game sends every value of the chosen paint (SPSP) to every shader of the car that names it (forza-decal-re.md, 1.1 to 1.3, confirmed-static).
- `g_vec4TintColour1_Alpha` is one of them, stored per paint, and no compiled shader of `dngvehicles.sp` reads it (CTAB scan of 198 shaders: 12
  declare it, 0 read it; the control, TintColour2, is read by 12). `menusmaster.sp` has a shader that does read it: check the garage.
- So: the paint's stripe colour goes in .xyz and its strength in .w (0: that paint has no stripe); a mode of FORZA_Decal uses it as the ink with
  the texture's alpha as the mask. A paint record is full at nine values (0xDC bytes), so this slot is the only one free.
- Our own tools read the slot's .y as "metallic" (paint.is_metallic): that flag must come from elsewhere.
- Gain: 54 striped cars over the four games; more than one stripe colour on 35 of 42 (FM4), 15 of 17 (FH1), 21 of 26 (FH2), 30 of 36 (FM3);
  stripes on some paints only on 18, 8, 14 and 15 of them.
- Falls out of it: tone-on-tone stripes (the slot holds a shade of the paint), stripes without geometry on the Super Snakes, STRIPE_COLOUR_CARS and
  INVERTED_STRIPE_CARS (Veyron, Corvette Grand Sport, R8 blades, MC12) by data.

## Others
- Sun banner lettering (ideas.md): the banner's artwork through FORZA_Decal without the paint blend.
- Race liveries: ours (livery.bake_paint, 104 cars of 597) prints the texture with the factory colour; upstream's route keeps the garage paint under it.
  Compare both on a few cars.

## Still not possible
- A livery the player picks: one texture per car; another livery is another car (as Jack's car is).
- More than 16 paints per car; a second changing colour besides the stripe's (the one free slot).
- Sharper than Forza's own 1024 texture, but for art we draw ourselves.

## Stripe colour per paint

Forza's body shader (FH1 0x7a3e8, confirmed-static) draws `A = lerp(PaintColor, StripeColor, T.a)` with `StripeColor.w = 1` and the texture's own
colour over the paint with 0. `Combo_Colors_Exceptions` has the colour per paint.

- The palette entry carries the stripe in `g_vec4TintColour1_Alpha`: .rgb its albedo, .w 3 (4: metallic paint). 12 of the 198 vehicle programs
  declare the name and none reads it (CTAB scan); the one in `menusmaster.sp` is `MenusMaster_2DMesh.fx`, flat menu graphics.
- `FORZA_Decal` uses it on unclipped live body paint. A paint without a stripe stores its own colour there, so the mask doesn't show.
- The Shift view writes (1,1,1,1) over the tints. If that covers this slot, the texture's own colour shows under the mask there. Not checked in game.
- `stripes.per_paint` keeps a stripe of several colours in the texture (GTO Judge, IROC-Z, Twingo). Its one-colour test is a chosen threshold:
  how Forza sets `StripeColor.w` is open.
- Open: cars whose base `nodamage` has no stripe, only a texture of its own for the striped paints (330 P4, S281, Silvia, Viper ACR 99, Viper 13,
  Mini JCW 09, Cooper S 11, Bel Air, Corvette Stingray 14). They have no stripe in the game.
- Open: the Renault 5 Turbo's bumpers and trim have their colour in the texture and stay salmon on every paint (Forza swaps the texture).
