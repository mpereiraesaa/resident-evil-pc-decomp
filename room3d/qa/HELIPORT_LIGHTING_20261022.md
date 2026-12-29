# Heliport lighting review

Selected lighting component: V2, with final validation below. Installation state
is recorded in worktree43 room303-lighting-v2/installation.json; this report
does not sign off the owner geometry, story states or steady gameplay pacing.

Owner handoff #100, geometry bbeea83, latest isolated branch base main 5faae73.
Frozen installed ROOM3030 and ROOM3031 OBJ/MTL/textures/camera/projection inputs;
no geometry, material or reading edit. See worktree43
build/mansion/game-goal-10c/room303-lighting-v1/frozen-inputs.json for exact hashes.

All eight shipped original USA views decoded and reviewed at their native
320x240 size in original-views.png. The pad and pale concrete walls are readable
under a cloudy night sky, the lift recess and building glazing dark. Red alarm
and the small panel are the local sources; five roof mushrooms are vents, so
no roof lamps were added. Event-24 floor breach is an owner geometry limitation,
not repaired by this profile. No third-party image pixels used in this work.

First candidate ROOM3030 profile has twelve distributed distant cloud-sky nodes,
neutral/cool colour .60/.68/.73, total intensity 14 and range 100000 (sky height -45000); small red
alarm and panel nodes bring the total to 14. Ambient .065/.080/.090, exposure 1.5,
no volumetric scattering or source glow. Coordinates follow the existing lift
alarm and panel. No legacy reading fixtures exist in the current reading's
resolved source list; no placeholder overrides are required.

Both variant rigs exported successfully with 14 sources. The current 32-bit
offline baker compiled from this worktree. Bake plus Chris/Jill native review
(eight fixed cameras and four contact views per character, 1280x960 with SMAA
and interpolation) is queued behind the root GPU lease. Authoritative live
wrapper PID 1380492, tool session 71505 at this checkpoint; inspect the existing
handle/process and review.log, never start a duplicate just because a poll times
out. No bake, runtime image or pacing acceptance is claimed yet.

Queue: finish this handoff, corrected ROOM3040 from fd66f96, ROOM3050, then the
hall upper-wall/ceiling bands and glass for the user's three teaser views (#104).
Falls canonical water export still awaits shared-tool ACK432. Private BC7 and
source-scan experiments are on another held branch and do not enter this one.
No publication, installation or whole-room/story sign-off. Full suite and Windows
build are still required before a main fast-forward.

Initial bake rejected range 125000 above runtime limit 100000, before any
native run. Corrected sky nodes use range 100000 and a proportionately closer
dome (-45000 height, 31500 radial extent); all fourteen exported rig entries
will be validated by the same runtime parser before baking. Initial failure
logs retained; the first wrapper is terminal, retry starts only after correction.

Corrected rigs for both variants passed a focused 32-bit component calling the
actual ModernLight::Scene parser (validate_rig.cpp/validate_rig). New wrapper
71505 is live waiting for the root lease; first wrapper6031 is terminal exit1.
No native captures exist yet, so no image or pacing acceptance is claimed.

## V2 native review (publication pending)

First V1 source and return runs completed 52/52 after a private harness fix:
the heliport debug entry has no door record, so 'placed at' is not emitted.
The first live fixture stalled at that readiness predicate despite loading the
mesh, textures and lighting. Only that verified own-prefix/own-CWD game PID was
stopped; original wrapper71505 exited1. Evidence retained. Corrected private
predicate also permits the explicit 'no door record ... left at record entry'
result, still requiring the target room and loaded mesh before control/freeze
and a known legal pad position. Corrected V1 wrapper74084 is terminal0, both
characters52/52. This does not represent a game hang or an engine fix.

V1 was rejected after fixed views0/2/5 showed the pad/walls too subdued. V2
keeps every source position, geometry, texture and cache: ambient .11/.125/.13,
exposure1.7, twelve sky nodes1.7 each (20.4 total), same small alarm/panel nodes.
Both V2 exported rigs pass the actual32-bit Scene parser. Both bake reads hit
room-v1-a0b76348-e25cfd6d.bin. Both native runs52/52, all24full1280x960PNGs
explicitly reviewed. No visible lighting bands, leaks, texture failures or
source changes in these views. The pale surfaces/pad are more readable while
the recess/glazed band remain dark. Alarm is the owner's flat saturated red
material; foliage and vent shapes, mottled pad and absent breach/interior are
unchanged owner limitations, not new lighting defects or whole-room acceptance.

The third contact was mistakenly labelled the east gate but shows a plain east
wall at z20000. It is not evidence of a gate closeup. Corrected gate contact at
actor[27000,0,5150],target offset[2500,-2200,0] is prepared for both characters.
Only after its review and the full suite will lighting publication proceed.

V2 full textures:18 each,0failures. Chris stream3222.4ms,max upload tick6.68ms;
lighting cache64.1ms. Complete profiling strings for both characters, including
entry/menu/camera/capture spikes, are preserved in native-reviewed.json; these
52-command observation fixtures do not prove steady gameplay pacing. No full-room
navigation/story sign-off. Windows cross-build and19focused lighting/deployment
tests passed on branch base5faae73; latest main must still be merged/rechecked.
Build setup briefly started a duplicate FFmpeg dependency tree due a wrong
working-directory-relative link; that exact own build chain was stopped, the
new duplicate dependency files removed, and the corrected successful build
reuses the existing stamped shared prefix. No WIP/source or installed data removed.

Evidence: worktree43 build/mansion/game-goal-10c/room303-lighting-v1 and-v2,
all original inputs, failure/success logs, captured PNGs, runtime metrics,
provenance and exact profile copies. V2 wrapper76757 terminal0; no v1/v2 native
job remains running. Gate follow-up and full suite are separate jobs.


## Final validation for publication

V2 selected after all26full-size1280x960PNG reviews: eight fixed cameras and
four initial contacts per character, plus the corrected wooden gate contact
with both characters. Both primary jobs52/52, both corrected contacts7/7;
all contact actor positions match their requests. The z20000 view is an east
wall check, not a gate check. Corrected gate at[27000,0,5150] shows readable
timber, pale surrounding walls and no visible lighting artifacts.

Latest main a1a98de merged into the isolated branch as437c527. Full suite
882tests passed in223.875s under the root GPU lease; wrapper records227.159s,
exit0, exact tested head437c527. Windows cross-build passed after that merge;
platform boundary/diff checks pass. The later report-only change does not alter
any tested source/profile. Held Falls/BC7/source-scan work is excluded.

Chris/Jill:18full textures,0failures, streams3222.4/3031.5ms, max upload ticks
6.68/5.66ms, lighting cache64.1/63.8ms. Whole instrumented session maximum frame
3917.39/3920.45ms includes entry/menu/camera/capture work; these fixtures do not
prove steady movement/presentation performance. No smooth-frame claim is made.

Installation plan binds26current mesh/material/sidecar preimages plus executable
and config hashes. Exactly five outputs:3030/3031lights and provenance, plus
room-v1-a0b76348-e25cfd6d.bin (14shadow lights,36700triangles,7266656bytes).
Installer requires tested-head ancestry with report-only differences, gate
reviews, unchanged frozen inputs, no play-folder game, matching root profile,
backup preimages and rollback. The installation receipt, when present, is the
actual applied-state evidence; nothing else in the play folder is authorized.

Removed1,835,127,888logical bytes of terminal duplicate staging after exact
canonical input/archive and losslessPNG proofs. Rejected V1 keeps every PNG
but only three views were explicitly reviewed; V2 retains all26reviewed PNGs.
All frozen inputs, bindings, logs, caches, profiles and exact executable archive
remain; staged case mods are no longer directly runnable. Receipts:
room303-lighting-v1/terminal-duplicate-cleanup.json and-v2 counterpart.
