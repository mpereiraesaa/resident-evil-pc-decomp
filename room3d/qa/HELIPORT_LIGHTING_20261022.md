# Heliport lighting candidate (not accepted or installed)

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
