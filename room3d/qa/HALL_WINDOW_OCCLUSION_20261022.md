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

## Explicitly reviewed appearance controls

CPU-only llvmpipe previews of `glazing-assembly-v1` and
`glazing-adapter-v2` were completed and all three views of each explicitly
reviewed. The first software-context attempt crashed because EGL selected a
hardware device while software rendering was forced. The corrected script
queries EGL device extensions, selects the advertised software device (2 on
this host), and asserts llvmpipe before loading images. This CPU-only control
did not use the shared GPU. The obsolete queued GPU offline render was
cancelled by its exact verified own PID; no failed/cancelled view is accepted.

The native stationary V1 check then completed, 18/18 transport steps in97.65s.
All four1280x960 captures were converted losslessly and explicitly reviewed.
The large central window wedge is reduced and the new glass is sharp, but
large lamp-arm wing shadows, coarse contact shadows around the casing and
a glass glint remain. This is NOT hall lighting sign-off or a teaser shot.
The original Chris model/fixture idle pose is not a final HD-character take.
The newer adapter's dark outer moulding and camera-shell change were not in
that native V1 case.

Observed:33full textures/0failures; cold stream13596.2ms,max texture tick5.41ms;
lighting BVH178.7ms, shadow25739.0ms,normals/AO7592.5ms,total33598.6ms.
Render-thread mesh uploads were65.7/56.1ms. After preparation the stationary
profile reports approximately60fps, but this is not a walking performance or
whole-frame maximum check. These load/upload costs remain open performance
work. Exact review and FPS range are in `native-glazing-v1/chris-modern-1/`
`review.json`; native executable SHA e0714d47... was the installed main build.

Ten original camera0 landmarks compared with the trial aperture/casing give
1.771px RMS/2.631px maximum distance in the320x240 original. The manual
observations themselves are uncertain by about1–2px. This supports the
approximate silhouette, not triangulated depth or full fidelity acceptance.
The original dark outer moulding is now represented by a shallow beveled
wood annulus around the pale stone in the proposed adapter. A third-party
HD image was viewed for shape reference only, never used as an asset source.
The adapter uses32arc segments to avoid the visible10segment silhouette of
the first private OBJ. All six focused adapter tests still pass (7.186s),
including correct glass/stone/wood depths in every wall orientation.

The adapter V2 appearance splice still sits on the earlier10segment shell
cut, causing a thin exposed-plaster seam around the32segment head. This is
explicitly rejected as a final assembly. The proposed Builder hooks restore
matching32segment spandrels; the hooked build must be rendered and gated.

Next causal lighting check: the same V1 geometry with actual geometric
bulb/candle centres and conserved warm B per-fixture energy, comparing the
existing64source option with this26source native baseline. This does not
re-open generic shadow blur work or remove architectural casters.

## Matched aperture and full proposal controls

Private `glazing-adapter-v3` cuts the same32-segment clear aperture used by
the adapter, with0.001unit diagnostic vertex precision. All three CPU views
were explicitly reviewed: the V2 exposed-plaster seam is gone. Its15exact
shell-only rays validate glass, opaque bars, stone, wood and unchanged wall.
All1239new assembly triangles are nondegenerate and classified as shell;
total161537triangles. All159249triangles outside the window/north plane
remain identical in positions/colours/UVs/alpha/materials/groups/labels.

`integration-proposal/integration-proposal.patch` is reviewable and passes
`git apply --check`. It has NOT been applied. Proposed source was executed
only in memory. Existing1060/2030/10C0/3070raw builds remain byte-identical.
The new window's2093vertices match between storeys after6800Y translation,
and the full pair retains identical UV lines and correct picture/opacity/
surface metadata. These are raw builder controls, not a complete export,
gate, stair-navigation refresh or installed-game acceptance.

The initial full-pair assertion failed. Diagnosis found160existing stair
vertices (40each in stair.0–3) differ by one unit between storeys. The current
unmodified main pair has exactly the same object/coordinate/multiplicity
signature as the proposal. The window introduces no discrepancy. Only IEEE
subtraction epsilon was normalized at0.001unit; real one-unit differences
were kept and reported. The initial failure log and independent baseline
comparison are retained. The full-room exact-identity requirement remains
unproven; the pre-existing stair rounding was not edited.

The general adapter validation additionally rejects outer borders that leave
no stone lining at the arch/sill, and bars wider than the aperture. Defaults
retain their existing geometry; focused checks are rerun after this guard.

## Actual-source native comparison remains unaccepted

The64source case completed18/18in127.75s, same V1 geometry/materials/camera
poses/executable and conserved fixture energy. All four PNGs explicitly
reviewed. The upward arm shadows move downward but remain broad hard cones;
this does not solve the final hall shadow quality. Stationary profile samples
span56.2–60.6fps.22textures streamed,0failures,3774.6ms/max texture tick6.97ms;
BVH132.3ms,shadow55296.7ms,normals/AO7893.9ms,total63415.6ms. Mesh uploads
94.6/79.2ms remain hitches to address. Cache warmth differs from baseline, so
these totals do not establish a loading speedup. No walking/whole-frame max
or teaser readiness claim is made.

A focused143point CPU centre-ray grid was corrected to an87point actual
visible-plaster subset;56hidden/non-plaster receivers are excluded. Three
valid legacy rays hit this fixture's brass, while both actual bulb rays are
clear at those points. That explains the upward-wing change, not area softness.
The full-grid data is diagnostic; only the validated subset supports that claim.

Current documented radius is optical glow, not an area-shadow parameter.
`mlVisibilitySurface` retains point-atlas PCF. Next test is blocker-distance
aware filtering against a finite-emitter reference; it must retain contacts
and every caster. [NVIDIA's PCSS integration notes](https://developer.download.nvidia.com/assets/gamedev/docs/PCSS_Integration.pdf)
are an algorithm reference, not evidence that our renderer already implements
it. No runtime shader, radius semantics or production cache format changed.
The64source native cache was read/exported through the production32-bit
key/payload verifier:483255corners,25165824atlas bytes,4512frame bytes.
`soft-shadow-control/inputs.json` binds the upcoming test to those hashes.
