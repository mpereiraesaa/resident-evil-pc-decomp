# Clear door-casing feet

Run `python tests/fixtures/room3d-shapes/skirting-clearance/render.py --out tests/fixtures/room3d-shapes/skirting-clearance`.

Eight native 854x480 images compare the same closed tan casing with blue
baseboards or decorative blocks at its feet. The before views show the default
trim covering the casing. The after views opt in to clipping at the casing's
outer edge, exposing its feet down to the floor. These are diagnostic colours
and synthetic geometry, not original game art or room acceptance.

Set `frame_cuts_skirting = true` on a door to clip that floor's baseboards and
dentils to the frame footprint (`span` plus `frame_width` at each end). It uses
the same wall-plane tolerance as the existing doorway cuts. The wall opening
and leaf dimensions remain unchanged. Raised doors and frames on another floor
do not remove this floor's trim; the door's bottom must meet that floor.
Overlapping footprints form one removed interval.

The option defaults to `false`, preserving the previous geometry and texture
coordinates. It requires a boolean, and an enabled frame requires a positive
finite width. Frame feet continue to follow widened spans and inherited floor
heights. The source art and physical trim thickness are separate room choices.
