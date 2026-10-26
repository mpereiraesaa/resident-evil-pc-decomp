# ROOM2110 / ROOM7110 terrace-passage material QA

Final status (2026-10-26): V11 is on main and installed for both characters
and both stages. The paired 27-object gates have zero blockers; Chris and Jill
fixed/modern walks, north-door transitions and the wall-stain close view
passed. The baked texture and lighting caches are installed. See
`ROOM2110_7110_INSTALL_20261026.json` for installed hashes and build/test
results. The QA planner produces only one midpoint stop in this narrow
corridor; the separate manual door and stain poses cover its important ends.

Development branch: `room3d/codex-2110-material`; the rest of this note
preserves the trial history and its earlier pending states.

Source reviewed: the three Stage 2 HD backgrounds (`RC2110`–`RC2112`), the
original passage reading, and the matching return reading. Camera 0 shows
cream plaster, a nearly black lower wall, a blue-grey runner, a mirror shelf
with a blue vase, and a two-shade brass wall lamp. Cameras 1 and 2 show the
second door, age marks in the plaster, blood on the wall and runner, dark
floorboards at the runner edge, and a dark framed ceiling recess.

The pair now uses existing 4096 px library materials for plaster, ceiling,
floorboards, runner, and wood/paneling. The lower-wall panels have shallow
physical relief; the wall lamps use the source's paired glass shades. Both
doors have art leaves, with the edge-on south leaf borrowing the clear north
leaf. The runner uses a repeatable blue-grey material so a blood mark from one
source camera is not stretched along the whole corridor. The old camera-2
plaster exemplar was removed because it overrode the 4K map, and three round
fittings were raised from 10 to 16 segments after the first audit.

Initial material-only paired offline export: ROOM2110 and ROOM7110 each had 5,790 triangles,
11,348 vertices and 15 audited objects. Both door leaves have 100% source-art
coverage. The original mirror leaf had 31% coverage and painted an unrelated
green floral patch; the arched recess trial below replaces it. Both initial no-render gates report zero hard
geometry, paint or loader findings and 30 open visual/orbit blockers each.
The whole-room gates correctly remain failed because those views were not
reviewed. Both TOML readings load, the return copy is synchronized, all five
library maps are 4096 × 4096, 199 reading/quality tests pass, and the
platform-boundary and `git diff --check` checks pass.

Open gates: remaining source-fit and orbit views; native Chris/Jill traversal, lighting
and performance; merge against current main and install with `.r1p` preview
companions. The alpha-masked runner spots below need native review, and the
arched frame and ceiling recess need close visual review. This is a
private candidate, not a room sign-off.

## East-wall blood detail trial

The wall smear is now a shaped, source-art detail over the library plaster in
both readings. Its outline was measured in RC2112 camera-2 pixels and each
vertex ray-intersected with the east wall (`x=3900`); it covers approximately
`z=9988..11276`, `y=-2931..-2327`. Reprojection puts it beside the north
door in RC2111 as well. The rest of the wall remains tiled 4K plaster; the
runner spots were added separately in the later trial below.

The first paired wall-smear scratch exports each had 5,858 triangles, 11,516
vertices and 16 audited objects. The blood art
leaf had 100% source coverage in both rooms. Camera-1 and camera-2 software
previews were visually checked for placement, and both geometry and paint
audits reported zero failures. That scratch was superseded by the arch-recess
trial below and pruned to save disk space. This is source-placement evidence only, not a native visual or
room acceptance.

## South-end arched recess correction

RC2110 shows a dark recess behind the shelf and blue vase, bounded by an
arched wooden frame. The old `[[painting]]` generated a green floral patch
unrelated to the source and only 31% art coverage. The paired readings now use
the existing physical `arch_panel` geometry with a dark library material and
wood rim, preserving the separate posts, shelf and vase. The source camera-0
preview no longer shows the floral patch, and the opening remains dark behind
the vase. The fitted arch still lacks the source's diagonal wood tracery and
the shelf/vase silhouettes need closer native review.

The superseded arched-recess scratch exports each had 6,410 triangles,
12,682 vertices and 16 objects. Both doors and
the blood leaf have 100% source coverage. Both paired geometry audits report
zero failures, and ROOM2110's paint audit reports zero failures; ROOM7110's
paint audit also reports zero failures. That scratch was pruned after the floor
detail trial replaced it.

## Runner blood detail trial

Eight isolated spots were traced in RC2112 and ray-intersected with the runner
plane. The opt-in `floor_cutout` shape uses each local polygon over the tiled
4096 px carpet, and a source-derived red-chroma alpha mask removes the
photographed carpet from its leaf. The first opaque trial placed the spots
correctly but left tan polygon patches in close free-camera views; the alpha
trial removes those patches. The final local outlines extend 35% beyond the
traced colour to let the stain feather out before the polygon boundary.
Full-size close and approach orbit views of the largest and end spots were
reviewed. A slight cut edge remains on the largest spot from a low oblique
view, so native free-camera review stays open.

The paired scratch exports at that stage were `build/2110-blood-study/alpha-spots/room2110`
and `room7110`: each has 6,446 triangles, 12,790 vertices and 24 audited
objects. Both doors and all nine one-off blood leaves have 100% source
coverage. All eight spot leaves are RGBA with MTL dissolve triggering the
runtime's existing alpha path. The paired OBJ bodies match after room/title
normalization, and all spot PNGs are byte-identical. Both geometry and paint
audits report zero failures. The software QA renderer's RGBA path was updated
to preview the runtime blend; native confirmation, full orbit review,
lighting, performance and story walks are still required. No main merge,
install or room sign-off follows from these offline checks.

### First native alpha-path run

The Chris ROOM2110 scenario in
`build/2110-blood-study/alpha-native-chris` completed all eight transport
steps and loaded the exact 6,446-triangle candidate (`94dc4295` OBJ prefix).
The lighting preparation hit its cache (`cached=1`); the texture stream
replaced six full-size materials with zero failures and a 6.55 ms maximum
upload tick. All eight floor leaves are RGBA with alpha spanning 0–255 and
their MTL entries use `d 0.999`. Thus the candidate reached the native
transparent-material path without a load failure.

The three captured frames look along the east wall and show the wall smear,
door and actor, but do **not** frame the runner spots closely enough to judge
their blend. The runner's scenario `passed=true` therefore does not establish
native alpha appearance. A fixed original-camera-2 and close floor view are
still needed. The profiling output includes capture/context stalls, so its
session maximum is not a settled gameplay-frame bound. No main/play install.

### Fixed-camera floor confirmation

The follow-up `build/2110-blood-study/alpha-native-fixed` used the same OBJ
SHA (`94dc4295` prefix) in the original fixed camera 2 and completed all
seven commands. In its two full-size captures, the exposed runner spots show
the red stains on the dark carpet; the opaque tan polygons from the first
offline trial are absent. Chris hides some spots, and a low-angle close
native view is still open. The stream again completed with six full textures,
zero failures and a 22.34 ms maximum upload tick in this capture-heavy run.
The fixed view establishes that the native alpha path is visibly active at
normal gameplay distance; it is not full room acceptance or a frame-pacing
sign-off.

Both native scratch directories (824 MB total, including duplicate executable,
texture caches, logs and captures) were pruned after this review; the scenario
inputs and exact candidate mesh remain for a repeat run.

### Modern-camera floor detail check

Two further private Chris scenarios used the same candidate OBJ SHA-256
`94dc4295022a02a34353f30641eb3046ca93fcfe09cd5f756400f7a525c4d078`
and Win32 executable SHA-256 `59b793a732246d097a00d317b5b1846a811839bc8643e6b4fe737995d6a3ac23`.
The first placed Chris on the runner and captured two close `contact-view`
angles; the second moved him to `(2450,0,9500)` and looked at the blood from
the side. Both scenarios passed their transport steps (9/9 and 5/5), loaded
the two-light rig and streamed full textures with zero failures. In the
full-size native captures, exposed spots blend into the carpet without the
opaque tan polygon seen in the first offline trial. Chris still covers the
largest spot's outer edge in these over-the-shoulder shots, so these captures
do not clear the low-oblique seam concern or the room's visual gate. The
remaining check needs an unobstructed free-camera view of the edge, followed
by the full Chris/Jill room walks and settled timing. Nothing was installed.
The duplicate Wine executables, caches, raw PPMs and logs from these two
scenarios were then pruned (~857 MB); their two reviewed PNGs and result JSONs
were retained at `build/2110-blood-study/native-alpha-evidence/` at the time
of that review.

The residual low-oblique seam had a measurable cause in the earlier V alpha
maps. Sampling each of the eight exported `flatart-2..9.png` textures along
its **actual polygon edge** finds maximum alpha from 70 to 255/255, even
though the chroma mask fades around the red spots. A prototype polygon-edge
fade from isolated tool branch `room3d/2110-alpha-tool` (`826fe912`) reduced
the sampled maxima to 0–2/255 on those same maps without changing the mesh
or centre coverage. The 201 focused tool tests passed. That prototype was
source evidence; the published tool and paired re-export are recorded below.

### Re-export after the polygon-edge tool reached main

The opt-in tool is on main at `371bfa36`. Its exact publication branch passed
1073 Python tests (two skipped), the Windows cross build, and the platform
boundary check. The paired private re-exports under
`build/2110-blood-study/alpha-edge/room2110` and `room7110` each have 6,446
triangles, 12,790 vertices, 24 audited objects and 6 cold-load `.r1p`
companions. The geometry body is identical across the pair after the title
and MTL header, and all eight spot PNGs are byte-identical. Both geometry
audits report 0 failing objects and both paint audits report 0 failing objects.
No main room commit or play-folder install was made.

Sampling 1,025 points on every edge of each **expanded mesh polygon**, at the
exported texture's resolution, gives these old-to-new maximum alpha values
(`flatart-2` through `-9`, out of 255): 70→0, 255→2, 74→1, 231→1, 76→1,
132→1, 201→1, 87→1. Each new spot still reaches 255 alpha at its centre.
Thus the generated texture no longer presents an opaque cut boundary; the
mesh and its source placement are unchanged.

The new Chris native scenario ran 9/9 commands with the exact unchanged OBJ
SHA-256 `94dc4295022a02a34353f30641eb3046ca93fcfe09cd5f756400f7a525c4d078`
and exe SHA-256 `219fe70922771cb9bc5eb88df48240c5a1b9eb6a87d2240bcc5a7c960eb88684`.
It loaded two lights, showed 17 cold 512 px previews in 133.7 ms, finished the
background-light preparation in 1,710.5 ms, and streamed six full textures
with zero failures and 6.67 ms maximum upload tick. A late profile window
reported 60.1 fps, p95 17.96 ms and max 32.87 ms; the capture and test
commands mean this is not a settled walk-frame bound. The two native pictures
show spots blending into the runner without the former tan patches, but the
actor still covers part of the near edge. No fatal Wine exception was logged.

Unobstructed software-renderer views at a long low angle and at eye
`(2800,-350,11000)` looking to `(3000,-10,11800)` were checked at 854×480.
The close spot has a smooth edge with no visible polygon boundary. The new
and old close renders differ at 6,323 pixels (585 by more than 5/255, maximum
channel difference 27); this confirms the new alpha is present in the QA
renderer but does not substitute for an unobstructed native camera. Remaining
room work includes the arched wood tracery/source fit, complete orbit review,
Chris/Jill room walks, lighting sign-off and settled frame pacing.
The superseded `alpha-spots` pair and the 418 MB duplicate native fixture were
pruned after this review; two native PNGs and its result JSON were retained at
`build/2110-blood-study/native-alpha-evidence/` at that time.

### Arched shelf source-fit follow-up after the reboot

The camera-0 source shows a V-shaped timber brace and crossbar above the dark
recess, two turned end posts, and a waisted blue vase. The previous reading used
three plain cylinders and had no brace. Both paired readings now use lathed
profiles for the posts and vase, a closed crossbar and two diagonal boards.
Their heights were checked by projecting the source fittings into the original
camera and reviewing the new 640 × 480 preview against `RC2110.webp`. The first
brace trial was cropped above the view; the revised brace and post tops are
visible in the expected top band. This is a source-fit improvement, not a room
visual sign-off.

The paired scratch exports at `build/qa/2110-review-v2/room2110` and
`room7110` have 7,980 triangles, 15,810 vertices and 27 audited objects each.
The earlier `build/2110-blood-study` scratch directory is absent after the
reboot; the current paired exports carry the candidate forward.
Their OBJ bodies match after the three room-specific header lines; all nine
one-off detail PNGs match byte-for-byte. Both geometry audits report 27 objects
with 0 failing; both paint audits report 27 objects with 0 failing. The
crossbar's initially open underside was closed before those final audits.
The complete orbit, unobstructed native blood-edge check, paired walks,
lighting and settled performance remain open. No main room merge or install.

After the fit commit, the ROOM2110 orbit renderer generated 275 poses across
all 27 objects at `build/qa/2110-review-v2/orbit-all`. The shelf contact sheets
and all three fixed-camera previews were checked; the camera-2 blood placement
was compared with `RC2112.webp`. The full-size orbit images have not all been
reviewed, so the orbit gate remains open. The duplicate shelf-only orbit
scratch was removed after the full set was generated.

### Native paired passage and south-shelf lighting check

The current candidate ran in private modern-camera Wine sessions with Chris in
ROOM2110 and Jill in ROOM7110, using executable SHA-256 `219fe70922771cb9`
and the exact paired OBJ hashes `b9652962ec6d7b0c` and `a133a7859ccf9fb7`.
Both loaded their own mesh and completed their scenario transport (11/11 and
9/9). Chris walked from `z=3000` to `z=12970`; Jill walked the other direction
from `z=12000` to the south stop at `z=2296`. The logged floor support stayed
present at the inspected endpoints. Both sessions streamed six full textures
with zero failures and at most 4.65 ms upload tick. Background lighting prep
took 1.21 s and 1.44 s, respectively. These runs cover straight passage
traversal, not every door/action or a complete room visual sign-off.

Jill's south-end capture exposed hard stepped static shadows from the nearby
sconce across the arched shelf wall; the source art has no such strong shadow.
The private ROOM2110 profile now disables the static shadow for `sconce.0`
only. The exported paired `.lights` files differ from their baseline by the
single `static_shadow 0 0` line. The first comparison run stalled in the test
harness's debug-menu picker before entering the target room and timed out;
the documented retry reached ROOM7110 (4/4 commands). At the same south-end
pose its native capture no longer shows the stepped wall silhouette, while
the sconce light and actor shading remain. The right-wall sample's mean RGB
rose from 0.198 to 0.250 (0–1 scale). The changed rig prepared in 1.00 s;
six textures streamed with zero failures and 4.92 ms maximum upload tick.

`RE1_PROFILE=1` reported full-session stable-room maximum whole ticks of
54.80 ms for Chris and 45.81 ms for Jill's baseline walk; the lighting-trial
capture run reached 58.10 ms. These are capture/startup-contaminated maxima,
mostly present/pacing rather than room geometry time. Later settled Chris
windows ran at 60.1 fps, with a 18.61 ms frame maximum in the last logged
window. A settled, capture-free paired walk is still needed for DoD 12.
The new lighting profile is private; no play-folder install or main merge.

### Door-leaf crop candidate (native approach pending)

Full-size review of the two built `doorart` leaves found that their 100% art
coverage concealed photographed plaster at the side and floor at the foot.
The camera-2 door probe showed the leaf inside the dark frame, around
`z=11380..12670`. Both readings now use that span for the north-end east-wall
door; the south-end door continues to borrow the same leaf. The photographed
floor is replaced below 76% of the rectified leaf with the door's own upper
panel/rail pattern, and two narrow repair strips remove hinge/casing marks at
the right edge while retaining the brass lever. The final full-size leaves
were visually checked: no plaster or floor remains in the picture.

The final paired scratch export is `build/qa/2110-door-v3/room2110` and
`room7110`, each with 8,004 triangles, 15,858 vertices and 27 audited objects.
The OBJ bodies match after their three room-specific header lines; both door
leaves and all nine one-off detail PNGs are byte-identical between the pair.
Both geometry and paint audits again report 27 objects with 0 failures. A
Chris native door-approach run was started but stopped at the user's request
to halt testing for one hour on 2026-10-26 12:51 UTC; it supplies no result.
Door reachability, final native appearance, full orbit, lighting sign-off and
settled performance remain open. No main merge or install.

The source RDT's east door is action slot 1, with an interaction rectangle
`x=3600..5600`, `z=11500..14000`. The refined visible leaf begins at
`z=11380`, leaving a 120-unit edge outside that script rectangle. On the next
native pass, approach the door from the corridor centre at `z=12100` and
again near its south jamb at `z=11450`; inspect both the rendered leaf and
whether the interaction answers. If the edge fails, add a narrow
`[[action_zone]]` adjustment for slot 1 rather than changing the RDT's lock
or destination. The corridor route should also cover centreline stops near
`z=3000, 6000, 9000, 12000`, both characters and the Stage 7 return.

### Native north-door action and modern-only reach trial

With the exact V3 mesh (`886d2fe2...`), the first Chris test placed him at
`(3650,0,12100)` facing yaw 1024. Collision moved his centre to x=3412,
outside the original slot-1 action rectangle's x=3600 start. Enter did not
open the door. The pre-action capture shows the dark, recessed leaf and brass
lever without photographed floor or plaster on the leaf; the right wall's
one-off red smear is visible and remains a separate source-fit review item.

Both readings now specify a modern-only slot-1 zone at x=3200..5600,
z=11350..14000. It leaves the original fixed-camera action rectangle,
destination, type and lock untouched. A private `.layout` trial from that
reading loaded with log `1 modern-only action zone(s) available` and
`action slot 1 moved`. The identical Chris position and Enter then produced
`[roomtrans] ... source=2:11 destination=12`, followed by ROOM2120 at the
original RDT arrival `(19600,0,27000)` yaw 0. The scenario finished 7/7
commands; its `passed` result alone is a transport check, while those logs
prove the actual door action. No geometry changed and nothing was installed.

The paired Jill Stage-7 test never reached ROOM7110: the debug-menu harness
stopped at `await_picker` after its initial room-06 menu opened and timed out
at 220 s, with 0/7 scenario commands. It is inconclusive for the return
door. The Stage-7 RDT has the same slot-1 record; return reachability still
needs a successful runtime check. The room's full orbit, lighting and
capture-free timing gates remain open.

A retry with the same Stage-7 mesh, layout and seven-step scenario did reach
ROOM7110 as Jill. Her centre settled at `(3462,0,12100)` within the adjusted
zone. Enter produced `[roomtrans] door animation bypassed: skip=1 seam=0
source=7:11 destination=12`; ROOM7120 then loaded at `(19600,0,27000)`
yaw 0. The retry completed 7/7 commands. Thus the modern north-door action
is verified for Chris in Stage 2 and Jill in Stage 7; the first Jill attempt
was a transient picker failure. Full visual orbit, paired walks, lighting and
settled timing remain open.

The staged V3 lit QA walk then completed for Chris and Jill over ROOM2110
and ROOM7110. Each character reached the planner's single waypoint in each
room under both fixed and modern cameras: zero blocks, divergence, mesh
findings or void frames. Four contact sheets were reviewed; the lamp pool,
runner, wall relief and actor response have no visible leak at the midpoint.
The planner's clearance covers the narrow corridor at every coarse grid
point, so its small-room fallback selects one central stop only. This walk
does not review the blood marks or the north door approach; manual poses
remain necessary. Six full textures streamed per room with zero failures;
the return reused the prepared lighting cache. The V3 lighting and final
frame timing are still private candidates, not signed off.

Five native manual poses at x=2900, z=3000/6000/9000/11500/10300 on the V3
mesh completed 16/16 scenario commands; the inspect logs kept each requested
position. The runner and door remain solid, but the east-wall blood cutout
near z=10300 is visibly wrong from the modern camera: the red stain carries
a large dark grey wedge of its photographed wall to the polygon edge. The
source mark in RC2111 is a smaller, feathered red patch. This is a source-fit
blocker despite V3's zero paint-audit failures. Both readings now trial
`art_alpha = "red_chroma"` on that cutout, using the same runtime alpha path
that passed for the eight floor spots. Its paired rebuild and native result
remain pending; V3 is not accepted or installed.

The V4 `red_chroma` mask and V5 stricter `red_chroma_wall` mask were each
exported as matching Chris/Jill pairs. Their OBJ bytes stayed identical to
V3, and the only image change was the wall mark's `flatart-10.png`. The V5
native close pose still shows a broad dark tail beside the door. Comparing
RC2112 with the extracted texture shows this tail is in the original blood
mark itself, not merely the photographed plaster. A V6 trial turns off
extra scene lighting on this one decal to test whether the red source art
remains legible at a modern close camera. No version is signed off yet.

V6's unlit wall cutout rendered essentially the same dark tail. V7 tapered
the extracted wall mark's alpha across its long photographed tail; the PNG
alpha changed substantially but the remaining close-view body still read
as a large black patch. These trials show the problem is the mark's very
dark source pixels under a near view, not missing alpha alone. V8 keeps the
taper and trials a brighter source gain on only this decal. The close native
view must improve before this shared mask mode or paired room files can be
published.

The V8 retry completed 4/4 native scenario commands. Its brighter decal
made the part beside the door visibly red, but the outer half remained a
large black silhouette, so V8 is still rejected. V9 trims the photographed
mark's world outline at z=10600, retaining the head beside the door; the
wall cutout now passes its actual polygon to the alpha-edge feather rather
than leaving a hard cut. This narrower candidate requires a new native
close view before acceptance.

V9 completed 4/4 native commands and removed the large black outer tail,
but the shortened mark ended in an obvious straight vertical edge at the
close wall view. V10 keeps the narrower footprint and widens the decal's
polygon-edge alpha feather from 12 to 80 texture pixels. Its native close
view remains the acceptance check. The earlier V7 spatial taper was removed
because it did not visibly solve the outer tail.

V11 found the actual cause: `wall_cutout` placed an opaque plaster back face
behind the alpha-painted front. The black shape was that back face showing
through the mask. Alpha wall cutouts now emit only the front polygon, while
solid cutouts retain their back and edges. The original traced wall-stain
outline and 12-pixel edge feather are restored. The Chris native close pose
completed 4/4 commands and shows a red head with a narrow ragged tail that
fades into the cream plaster, with no rectangular black silhouette. The
V11 geometry audit reports 27 objects and zero failures. Its matching Jill
return export, paint audit, orbit and final timing remain to review.

The V11 return export matches the ROOM2110 OBJ body after its three
room-specific header lines. Every exported PNG and the `.lights` payload
matches byte for byte. ROOM7110 also passes 27-object geometry and paint
audits with zero failures. Final staged Chris and Jill QA walks each reached
their one planned waypoint in ROOM2110 and ROOM7110 under fixed and modern
cameras: zero blocked or diverged stops, findings or void frames. All four
contact sheets were reviewed. These midpoint walks do not replace the
manual north-door and blood close-up checks already described; orbit review
and capture-free settled timing remain.

All 27 ROOM2110 V11 orbit sheets were rendered and reviewed, including both
doors, the eight floor marks, the wall stain, shelf/mirror/vase group,
sconces, walls and floor. No new visible seam or misplaced surface was
found. The ROOM7110 OBJ body and PNGs are byte-identical, so the same orbit
views apply to its geometry and paint. Both defect ledgers now record every
view, and rerunning each no-render gate reports 27 objects and zero
blockers. Only final capture-free timing, publication and install remain.

The capture-free V11 Chris ROOM2110 replay then completed four control and
inspect steps with no screenshot or camera switch. After room preparation
and streaming, its last two full 121-frame windows were clean: p95 17.63
and 17.82 ms, maxima 17.92 and 18.87 ms, each 0/121 above 25 ms. Earlier
windows include startup and room loading, including expected long stalls;
those are not steady rendering samples. Publication and owner-only install
remain.
