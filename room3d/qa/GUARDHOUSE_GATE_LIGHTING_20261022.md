# Guardhouse gate lighting review

Selected lighting component: V2. Final validation is below; actual installation
state is recorded in worktree43 room304-lighting-v2/installation.json. Earlier
sections retain rejected-trial history, not current pending native work.

Lighting-only work for owner #101/#102, corrected geometry fd66f96. Branch
base main aeb1798. Frozen installed ROOM3040+3041 meshes/materials/camera and
projection sidecars; no reading/geometry/MTL edit. Original USA camera0-5 decoded
and explicitly reviewed at native size (camera4 has no own HD reference).

Original art: tall damp stone passages open to the sky, green-grey cast, brighter
east entry rubble floor/beam and a dark red-brown guardhouse doorway. No visible
lamp/window. The source reading's three weak generic fills are disabled.

V1: twelve broad sky samples plus four weighted east-entry sky samples,
ambient .09/.105/.09, exposure1.65,16sources. Both runtime rigs parsed in the
actual32-bit Scene component; cold bake976.144ms, return cache hit. Both native
jobs44/44 (six fixed views plus four contacts per character). Only the first
three Chris captures were explicitly reviewed: walls too dark because the
narrow tall passages block most direct sky. V1 rejected on readability; this
is not full-image acceptance, a game error or an owner geometry modification.

V2: same frozen inputs,16sources. Eight sky samples preserve total18 intensity;
two weighted east-entry samples preserve2.8; six directed helper bounces
approximate reflected green-grey sky on the two walls of each passage leg.
These helpers are an indirect-light approximation, not modelled lamp fixtures.
They point horizontally with a small downward component, cone.55, range8500,
intensity.65, radius160, no flicker. Ambient .22/.25/.22, exposure1.8. Original
three generic fills remain disabled. Both exported rigs pass the actual32-bit
runtime parser, including numeric/range/spot validation. No native appearance
or frame-time acceptance yet.

V1 wrapper34127 is terminal0. V2 wrapper57447/PID1431149 is live queued on the
root GPU lease at this checkpoint. Inspect its existing handle/process and
review.log; never start a duplicate after an observation timeout. It will bake
both variants and run Chris/Jill at1280x960 with SMAA/interpolation. Known legal
actor positions and contact targets were derived from the corrected reading:
east crank gate[27500,0,3900], corner[25500,0,14000], middle[14000,0,16500],
guardhouse door[4000,0,28000]. Each target needs actual capture inspection.

Evidence under worktree43 build/mansion/game-goal-10c/room304-lighting-v1 and-v2:
original-views.png, frozen-inputs.json, exact profile copies, preparation scripts,
bakes, runtime parser, native fixtures/logs/results. Source mesh7520triangles.
No install/publication/full-room/story or steady-frame sign-off. Full suite,
Windows build, final image review and latest-main merge still required before
root main advances. Next handoff3050, then user's hall shadows/glass priority;
3060 queued after the hall, per mailbox445. Falls shared exporter ACK432 pending.

## V2 visual selection

V2 wrapper57447 terminal0: both characters44/44, six fixed cameras and four
contacts each. All20full1280x960PNGs explicitly reviewed. Actual actor positions
match all requests. The passage walls are more readable without lifting the
doorway into a bright pool. No visible lighting band/leak/texture failure in
these views. Reflected-sky helpers remain an approximation, not physical lamps.
The crank's rust material remains very dark and the timber cladding/stone
textures visibly repeat; these source material properties were not changed.
Owner geometry/navigation/story and steady movement acceptance are separate.

7full textures each,0failures. Chris stream1901.9ms,max upload tick7.47ms,
lighting cache88.9ms; Jill1458.9ms,max7.84ms,cache63.4ms. Whole instrumented
entry/menu/camera/capture maximum3918.45/3917.12ms is retained; no steady-frame
claim. Cold bake3050.31ms for7520triangles; return hit, same
room-v1-980952aa-98605459.bin key. Complete profiling strings and20reviewed image
hashes in-v2/native-reviewed.json. Windows cross-build passed at branchb7226a5.
Latest main is stillaeb1798; full publication suite is the remaining check.


## Publication validation

Latest main aeb1798 present in branch c1ec9d3 (explicit merge check up to date).
Full suite882tests passed in248.047s under root GPU lease; wrapper exit0 in
250.548s, bound to exact tested headc1ec9d3. Windows cross-build, platform
boundary and diff checks pass. This final report-only commit does not change
the tested profile or code. Both native jobs are terminal44/44; all20full-size
images reviewed and all four actor positions per character verified exactly.

The installation plan changes only3040/3041rigs+provenance and the compact
room-v1-980952aa-98605459.bin cache (16lights,7520triangles,6652448bytes).
Eighteen current mesh/material/sidecar preimages plus executable/config hashes
are bound, and the installer requires backup/rollback, no play-folder game,
tested-head ancestry with report-only differences and identical root profile.
See installation.json for actual applied state. This is a lighting component
handoff, not a new geometry/navigation/story/combat or smooth-pacing sign-off.
Source material repetition and the very dark rust crank remain unchanged;
no alteration to the corrected east rubble floor or other owner geometry.
