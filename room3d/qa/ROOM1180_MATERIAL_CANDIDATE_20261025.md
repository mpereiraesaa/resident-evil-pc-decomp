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
no-render gates find **zero hard geometry failures** across 23 objects and 49
open visual, source-fit and orbit entries. The door surround and wall lamp have
soft procedural-pixel findings. The paired return reading is regenerated from
1180; both exporters report the same material bindings and door-art coverage.

The unlit preview is much darker than the source art. Material colour and the
physical wall-lamp rig need native fixed/free-camera review. The source fit of
the chest, barrel, ceiling and door surround, full orbit, both-character
gameplay, item/story state and performance remain open. This is a candidate,
not a room sign-off.
