# Hall window occlusion diagnosis — private, not installed

The north upper-gallery shadow is architectural occlusion from the proud
window frame, rather than a malformed polygon or a spurious shadow caster.
The existing arch consists of segmented quads. Exact-ray probes hit its stone
head from both adjacent wall sconces. Finite source sampling retains the
central umbra, so blurring the shadow atlas is not the selected correction.

A private depth control retains the full stone caster set, window XY
silhouette, UVs, colours, materials, groups, face count, other room geometry
and warm B light positions, energy and cones. It moves the pane from 50 proud
to 250 recessed and the arch from 140 proud to 20 proud. The piecewise depth
transform also makes the sill about 31 proud / 567 deep, rather than 220 proud
/ 170 deep; the jamb back becomes 300 deep. These are authoring hypotheses,
not depths triangulated from original art. All six original gallery cameras
were inspected; only camera 0 shows the window.

The explicitly reviewed `recess-depth-control/depth-comparison.png` compares
production 128px shadows, a 256-sample finite-source reference, and the depth
trial using that reference on the north upper wall. The large central wedge
vanishes in the trial, while contact shadows remain. Maximum display-space
increase is .1693. This is a white Lambertian diagnostic without textures,
specular, fog, native gameplay or full-hall visual acceptance.

The wall remains solid behind that diagnostic pane. A subsequent private
`opening-control` cuts its existing clear arch from coplanar shell faces and
adds the curved reveal: removed area 16,581,493.835929 square room units matches
the polygon area to floating-point precision; 77,645 original faces are kept
verbatim. It still retains the old opaque window picture, including depicted
architecture. It is not a finished glazing asset or an installable room.
Actual shared builder/readings changes await the geometry owner's scope ACK.

## Reproducible finite-source probe

`tools/check_static_area_visibility.cpp` is a standalone port diagnostic,
not a game translation unit. It reuses the offline loader and shadow BVH,
evaluates 64 samples per receiver and 256 samples on the oracle grid, respects
actual light cones, and checks identical results with one/four workers.
Four workers share a bounded queue; thread creation failure falls back to the
caller. Input positions, normals, counts and exact file extent are validated.
The binary format and build command are in its header.

A native Linux 32-bit build and static MinGW 32-bit build under a private Wine
prefix produced bitwise identical visibility and radiance for the same 64
recorded receivers, for both quadratures. Native results also match the first
64 receiver values from the original larger probe exactly. Ten malformed
receiver inputs (truncated header/rows, zero/oversized counts, invalid grid,
trailing bytes, NaN, huge position, non-unit normal) were rejected without
output files. These controls prove the probe, not a runtime lighting change.
Platform-boundary and diff checks pass. No full game suite is claimed for
this standalone diagnostic commit.

Evidence: ignored directory
`build/room3d-publication/43/build/mansion/game-goal-10c/static-area-visibility/`
contains input/source hashes, exact-ray blockers, the depth comparison,
opening preservation record, Linux/Windows controls and raw references.
The corner-interpolation experiment there is secondary: its finer mesh did
not improve every error metric and no renderer hook was selected.

Main, the installed hall/executable/configuration and user-selected warm B
lighting are unchanged by this private work. Gallery readiness still requires
a source-art-fit opening, opaque frame/tracery, glass-only material, backed-up
installation, native teaser views and both-character checks.
