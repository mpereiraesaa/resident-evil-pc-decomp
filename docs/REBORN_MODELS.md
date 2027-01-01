# The remodelled cast

The people, creatures and weapons of 1997, modelled as a game of 2003 would: round
shoulders and limbs, skin that bends instead of parts that meet, hair with locks,
hands that hold the gun, and materials that take the light differently. The
designs, faces, proportions and painted pictures are the original's; nothing comes
from the GameCube or HD versions.

**Switch:** `config.ini [Display] RebornModels`, on by default. 0 shows the
smoothed originals. `RE1_REBORN_MODELS=0/1` overrides it for a comparison.
The game finds the set by itself in `hd-models` of the `[Assets] Path` folder;
`RE1_HD_MODELS=0` shows the untouched models of 1997.

## Files

`assets/hd-models/reborn` (private, not committed), all `.r1skin`:

- `char1x`, `em10xx`: a body. Chris's game (`em11xx`) uses the bodies of Jill's
  unless it has a file of its own; `kRebornDoubles` in `SkinnedEntity.cpp` lists the
  models that share a file but whose joints start elsewhere.
- `wXX`: a weapon with the hand that holds it, one joint. The gun hand (joint 14 of
  a player) is always drawn from this file, so a body must not weigh anything to it.
- `em1008_00013ce0` and the like: a piece a file holds beside its body (Plant 42's
  bulb, the Tyrant's bare heart, a crow's folded wings), named by its offset.

Without a file the game draws the smoothed original, then the original.

`R1SKIN05`: header (joints, table offset, submeshes, virtual joints), a 3x4 bind
matrix per joint, the virtual joints of the face, then the submeshes. A vertex has
38 bytes: place (3 floats), normal (3 i16 / 32767), place in the picture (2 i16 /
16384), joints (4 u8), weights (4 u8 / 255), tone (3 u16 / 16384), material (u8), 0.
The tone multiplies the picture, to even out the patches it was painted in; the
material is an `EntityMaterial` of `MarniDX.h` and picks the shine, weave, fuzz and
glow in `ModernCharacterShader.h`. Versions 1 to 4 still load.

## Building

```
build/skin-proto-venv/bin/python tools/reborn_models.py --out DIR char11 em1000 ...
build/skin-proto-venv/bin/python tools/reborn_weapons.py --out DIR [w12 ...]
```

Look at the result in the game with `RE1_HD_MODELS_DIR` set to a folder whose
`reborn` holds it, then copy it to `assets/hd-models/reborn` with `atomic_copy2`
(`tools/room3d_storage.py`) while the game is closed.

- **People** start from the installed `.r1skin` bodies. `Body` welds the pieces,
  rounds them, joins the limbs and presses the painted folds into the surface.
- **Creatures** start from their rigid parts, posed in a frame of their own
  animation. Vines (`stem=`) are one round tube along their joints.
- **Weapons** are solids described by distance, in the place and size of the
  original's.

## In the engine

- A body that loses its head or a limb stays smooth: `SkinnedEntity_Stump` gives
  the skin of the lost joint to its neighbour, which closes the wound.
- Ground shadows and blood pools keep exact corners (`TextureDraw::corner`).
  Rounded to the original's 320x240 pixels, half a pool sank into the floor when
  seen from close by.

## Not remodelled

The flat roots and the web of `em100e` and `em1013`, the alternative outfits
`em1030`-`em1033`, and the unused weapon files `w06` and `w15`.
