# Enrico room lighting review — 2026-10-22

ROOM30A0/30A1 lighting component selected after corrected native observations
and both character walks. Install scope: both rigs, both provenance files and
one shared light cache, backed up with owner-input and executable/config guards.
Owner handoff: main 46cd3c1, mailbox #118. All eight HD references RC30A0–30A7
were reviewed at native size before authoring.

Four existing caged lanterns provide white-warm pools on olive stone, with dark
intervals between fixtures and at the hall end. No added fixture, geometry,
material, collision or navigation change. This uses the accepted point-light
path; the experimental hall area-shadow system remains parked.

The initial QA-on manual sessions are rejected controls. Their commands and
camera IDs completed, but QA cleared their camera locks and screenshots did
not show the requested fixed views. The scoped correction is documented in
QA_MANUAL_CAMERA_LOCK_20261022.md. Corrected sessions completed 52/52 commands
per actor. All sixteen fixed-view inspections per actor held lock=1; the four
free-view inspections held lock=0. Capture diagnostics independently show the
same ownership. All 24 manual images and eleven selected walk images per actor
were reviewed at native 1280×960, with SMAA and frame interpolation enabled.

Both normal-paced walks finished, reaching 21/21 sampled waypoints in each
camera mode for both actors: zero blocked routes, divergences, findings,
reachable/unreachable void, missing modern-camera samples or mesh errors.
This is a 2500-unit-spaced lighting walk, not proof of every possible route;
the owner's denser prior walk recorded a blocked fixed-camera leg. Enrico
events are disabled during QA, so the cutscene, items and story progression
remain unverified. Flat wall outlines, coarse dark material joints and sharp
fixture shadows remain. This is not full-room DoD acceptance.

Late stationary intervals held 60.1–60.6 FPS for both actors; maximum late
reported ticks were 33.60/33.34 ms (Chris/Jill). Whole manual sessions including
startup peaked at 3919.07/3909.03 ms. Intervals emitted after texture-ready
peaked at 116.56/557.78 ms; Jill's maximum was the first such interval, which
can include loading before readiness. Texture-upload tick maxima: 6.39/5.35 ms.
These results do not certify strict 16.7 ms pacing.

| Actor | Walk duration | Full-session frame max | Emitted-after-ready max | Texture-upload tick max |
|---|---:|---:|---:|---:|
| Chris | 119.29 s | 918.63 ms | 159.43 ms | 5.22 ms |
| Jill | 125.56 s | 991.89 ms | 134.91 ms | 6.01 ms |

Walk maxima include startup, captures and forced camera changes. Presentation
intervals are wall-clock gaps, not GPU execution times; see
PROFILE_TIMING_SCOPE_20261022.md.

The paired rigs are byte-identical. The verified cache covers 8,578 triangles
and four lights (1,984,640 bytes); offline cold bake 3565.59 ms, variant cache hit
56.17 ms. All 22 frozen variant entries (14 unique owner files) still match
installed geometry, material pictures and sidecars. The provenance now names
the committed canonical profile, with unchanged rig bytes.

Validation: 33 focused QA/lighting tests, the actual 32-bit QA flag-storage
regression, Windows cross build, platform boundary and diff checks passed.
Both native manual sessions and autopilots used the matching QA-fix executable.
The installed gameplay executable is preserved; the QA-only correction takes
effect when a later main build is installed. Lighting data needs no new runtime.

Private evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30a-lighting-v1/{preflight.json,native-v1-rejected.json,native-reviewed.json,
performance.json,qa-camera-validation.json,validation.json,installation.json}.
Raw captures are preserved losslessly as PNG with exact PPM-header/hash restore
records. This component review does not complete the mansion or whole-game goal.
