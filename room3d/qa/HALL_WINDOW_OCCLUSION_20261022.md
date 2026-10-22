# Hall window occlusion diagnosis — private, not installed

The north upper-gallery shadow is architectural occlusion from the proud
window frame, rather than a malformed polygon or a spurious shadow caster.
The existing arch consists of segmented quads. Exact-ray probes hit its stone
head from both adjacent wall sconces. Finite source sampling retains the
central umbra, so blurring the shadow atlas is not the selected correction.

A private depth control retains the full stone caster set, window XY
silhouette, UVs, colours, materials, groups, face count, other room geometry
and warm B light positions, energy and cones. It moves the pane from 50 proud
to 250 recessed and the arch from 140 proud to 20 proud. The piecewise transform makes the sill about 31 proud, rather than 220
proud. An earlier inference of 300-deep jambs / 567-deep sill backs was wrong:
the actual parsed stone vertices never extend behind the wall. The nominal
positive-depth branch of the transform does not affect any of them. These are authoring hypotheses,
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

## Revised private assembly control

A second private assembly uses approximate original camera-0 landmarks:
outer half-width 2100/head rise 1700, clear half-width 1300/head rise 900,
spring -10225, glass sill -7250 and outer sill -6800. Its glass trial is 250
behind the wall and casing 20 proud. It rebuilds the broad elliptical stone
frame, curved reveal, both side reveals and sill. This resolves the first
opening control's unlined side gaps, explicitly seen in its oblique render.
The side reveals in the first control were incorrectly assumed already deep.

The revised oblique render was explicitly reviewed. It has no visible side
gap, but the inspection pane is a blurry direct projection of the original
Capcom pixels and includes small bright border remnants. It is rejected as
a final material: not a 4K rebuild, no final transparency/tracery acceptance.
Nothing from a third-party pack was used to make that inspection pane.

Ten exact aperture/casing/outside rays pass, including five rays meeting the
pane at z27077 rather than shell plaster. All 159249 triangles away from
the window and coplanar north shell are bitwise identical in positions,
colours, UVs and alpha; material, group and labels also match. Total is
160325 triangles, with the same 24 degenerate triangles as the source.
The area removed from the shell matches the revised aperture polygon to
floating-point precision. These are focused controls, not a manifold gate.

Evidence scripts and outputs: `prepare_measured_assembly_control.py`,
`inspect_measured_assembly.py`, `check_assembly_aperture.py`, and
`measured-assembly-control/` beneath the ignored evidence directory above.

## Glazing and reusable builder proposal

`tools/room3d_recessed_window.py` is a new adapter, deliberately not imported
by the production Builder. `tests/test_room3d_recessed_window.py` supplies
the two proposed hooks only in a private subclass. The initial five focused tests
pass: all four wall orientations show the recessed pane and opaque frame at
the expected depths; arch spandrels restore the shell around the aperture;
a base/storey pair retains geometry and UV identity after 6800Y translation;
no new degenerate triangles are emitted; bad dimensions are rejected.
New heights and transoms are relative except the existing sill key, so no
new storey-shift key is required. Existing tools/readings remain untouched.

A private glass-only image was reconstructed with built-in image_gen using
only the direct Capcom-original inspection pane as reference. It is an
approximate generative reconstruction of the colored fragments, not a literal
trace. The result omits the depicted wall/casing and heavy straight bars.
The complete exact prompt is saved as `imagegen-prompt.txt`, with input/output
hashes and mode in `provenance.json`, in the ignored evidence directory
`hall-glass-authoring/glazing-candidate/`. The native generation is 1024x1536;
the existing `build/texgen/make_texture.py` RealESRGAN upscaler produced
2730x4095, not native 4K detail. Files are `hall-stained-glass-v1-1024.png`
and `hall-stained-glass-v1-4k.png`. Generated files are copied into the
workspace; no project reference relies only on the default image_gen folder.

`glazing-assembly-v1` adds closed opaque central stile, four horizontal bars
and curved perimeter sash with the existing black-enamel library material.
There are 161085 triangles (+695 against installed 160390). Glass trial
metadata is roughness .18, metal .02, height .04, emission .025, opacity .88.
This is a private candidate, not selected final material: close-up and native
views must be explicitly inspected before any appearance acceptance.
The existing warm B rig is unchanged. A stationary modern-camera ROOM2030
appearance run is queued in `native-glazing-v1`, using the current installed
executable and private Wine prefix; this does not test stair navigation or
constitute a backed-up installation or teaser readiness. No native result
is claimed while that wrapper remains queued/live.

The adapter now explicitly groups the complete assembly as `wall_window`,
then restores the previous group. Runtime camera collision casts shell-only
rays, and both the runtime parser and offline parser recognize `wall*` as
shell. Merely grouping the new pane as `window` would let those camera rays
pass through the freshly cut aperture. A sixth focused test checks that
panes and reveals remain in the shell for all four wall directions. All six
focused tests pass (6.912s); this source inspection and offline classification
check is not a native camera-collision acceptance test. The earlier private
OBJ appearance candidate still uses `window` grouping and is therefore not
a final navigation/camera candidate. Its stationary poses avoid that aperture
from behind; its captures can support appearance review only.
