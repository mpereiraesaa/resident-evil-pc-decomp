# Vegetation

Trees, hedges, ivy, grass and fallen leaves are **leaf cards**: a picture of a
whole branch, cut out by its alpha, on two to six triangles. Leaves modelled one
by one cost more triangles and still looked bare. First used in the fountain
court, `room3d/readings/ROOM3050.toml`.

## Pictures

`tools/foliage_cards.py SOURCES` arranges photographed leaves (ambientCG, CC0)
into five sheets in `assets/room3d-textures`: `foliage-branch`, `-hedge`, `-ivy`,
`-grass` (2 x 2 cards each) and `-litter` (tiles). Pictures named `foliage-*` are
the only ones the library keeps an alpha for. The packer scales the alpha of each
mip so the same share of it passes the cut; otherwise trees thin out with
distance.

## In a reading

Materials are `foliage.NAME`, each with an `[[exemplar]]` naming its sheet
(`tile = 1`; `gain` sets the brightness). The builders are in
`tools/room3d_foliage.py`:

| Object | Main settings |
|---|---|
| `kind = "tree", style = "cards"` | `at`, `base`, `height`, `spread`, `clear` (bare share of the trunk) |
| `kind = "hedge"` | `start`, `end` along a wall, `bottom`, `top`, `size`, `flip` (other side), `hang` (ivy) |
| `kind = "grass"` | `box`, `spacing`, `height`, `clear` (share left bare) |
| `kind = "litter"` | `box`, `tile` |

Lower the shell's `ceiling` under the treetops, so they stand against the sky.

## In the engine

The material name decides (`foliageKind`, `src/marni/ModernLightingBake.h`):

- **Cut-out:** metallic is stored as -1. The room shader gives a clear texel the
  far depth and no opacity, because the portable HLSL compiler has no `discard`.
  Cards are drawn after everything solid and take part in the depth prepass.
- **Shading:** the bake does not use a card's own plane. Each corner's normal
  points away from the leaves around it, and it is darker the deeper it lies
  among them (`FoliageField`). It needs no authored data and survives
  `room_space.py`.
- **Light:** it wraps round leaves and a little shines through them
  (`ModernLightingShader.h`, `leaf`).
- **Shadows** are baked, so one of a card's two triangles casts; grass and litter
  cast none. Nothing sways.
- The camera and other rays pass through leaves.

After changing a shader run `tools/build_modern_lighting_shaders.py`.
