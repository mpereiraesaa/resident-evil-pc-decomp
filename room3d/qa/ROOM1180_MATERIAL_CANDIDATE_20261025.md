# ROOM1180/6180 storeroom material candidate

Private branch `room3d/codex-1180-material`; no main or play-folder installation.

The two original 320×240 views in `assets/USA/Stage1/RC1180.pak` and
`RC1181.pak` show tan plaster, brown floorboards and ceiling timber, a panelled
wood door, a grey metal chest and a yellow barrel. The reading now uses 4K
library materials for repeated floor, ceiling, wall, crate, chest, drum and
iron surfaces. The door keeps its original-art leaf, which the exporter reports
as 100% art coverage. A stale camera-1 plaster crop was removed so the modern
view does not stretch that low-resolution image across the walls.

The first 1180 build was 4,192 triangles. Its no-render gate found open hoop
edges on the drum and three faceted small cylinders. The drum now has a
32-segment body with three closed metal hoops; the other cylinders have 24
segments. The final 1180 and 6180 builds are each 4,744 triangles. Both
earlier no-render gates reported **zero hard geometry failures** across 23 objects and 49
open visual, source-fit and orbit entries. The door surround and wall lamp have
soft procedural-pixel findings. The paired return reading is regenerated from
1180; both exporters report the same material bindings and door-art coverage.

The unlit preview is much darker than the source art. Material colour and the
physical wall-lamp rig need native fixed/free-camera review. The source fit of
the chest, barrel, ceiling and door surround, full orbit, both-character
gameplay, item/story state and performance remain open. This is a candidate,
not a room sign-off.

## Source barrel and lamp trial (2026-10-25)

An exact rebuild of the prior reading exposed a source mismatch that the
earlier no-render gate could not show: RC1181's aged yellow barrel rendered
grey from `lab-wall-ochre-mottle`. A room-specific yellow enamel albedo was
generated from RC1181 and upscaled through `build/texgen` to 4096². The source
candidate is `build/texgen/candidates/codex-storeroom-barrel-yellow-v1.png`
(SHA-256 `6540191ea79a0bf4c28b0016adc3587911ebcf0672e7c2ab9225dbef2d77e6ae`);
the ignored library tile is `assets/room3d-textures/codex-storeroom-barrel-yellow-v1.png`
(SHA-256 `77f90654317612b7cf1fc256cc5d3d944539ef2f4410fe75ec25e60a72621`).
Both paired readings use it. The new camera-1 preview and barrel orbit have a
yellow body rather than a grey one, but the offline preview is too dark to
establish the final lit colour; native lighting review remains required.

The current exact-mesh audit found the default wall lamp's ten open rim edges,
contradicting the earlier no-render hard summary. I am trialling this room's
existing closed bell style with an opal shade. Its geometry-only build has
5,252 triangles and the audit reports zero failures across 23 objects;
source silhouette and full paint/orbit review remain open. No shared builder,
main, or installed files were changed.
