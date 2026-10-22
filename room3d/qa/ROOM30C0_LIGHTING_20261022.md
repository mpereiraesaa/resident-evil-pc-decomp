# Black Tiger room lighting review — 2026-10-22

ROOM30C0/30C1 lighting component selected after both character walks and native
image review. Install scope: both rigs, both provenance files and one shared
cache, backed up with owner-input and executable/config guards. Owner handoffs
#120/#121; baseline main b0a53ff includes the black-enamel barrel-hoop correction.
All five HD references RC30C0–30C4 were reviewed at native size before authoring.

There are no visible lamps in the art. Subdued neutral/olive ambient and the
existing central diffuse helper reveal the web floor and brown plank doors.
No fixture is added; the helper approximates diffuse cave spill, not a physical
bulb. No owner geometry, material, collision or navigation change. This uses
the accepted point-light path, with no experimental hall-shadow runtime.

The RDTs contain four gameplay cameras, 0–3. The additional HD image does not
make camera 4 selectable: the first incomplete session requested it, was
rejected by the fixture command validation, and is retained as a failed control.
Separate corrected v2 sessions completed 36/36 commands per actor. Their eight
fixed-view inspections held lock=1 and four free-view inspections held lock=0;
capture diagnostics also retain the intended ownership (12 fixed and eight
free diagnostic rows per actor, including inspections and captures).

All sixteen corrected manual images were reviewed at native 1280×960: four
source cameras plus four free door/barrel views per actor. Eleven selected
walk images per actor were also reviewed: eight forward views spread across
the route, three reverse views. Total: 38 selected native images, SMAA and frame
interpolation enabled, all four sessions using the matching validated main QA
executable. Both normal-paced walks reached 27/27 sampled waypoints in each
camera mode, zero blocked/diverged routes, findings, reachable/unreachable void,
missing modern-camera samples or mesh errors. This is sampled movement coverage,
not acceptance of every possible route.

Appearance remains incomplete: walls read as angular bare rock, the floor web
as thin veins around large dark cells rather than dense old silk, and the
hanging web masses are absent. Flat/regular room outlines and simple door/barrel
detail also remain. Reported to the owner in mailbox #516. Lighting review does
not accept those surfaces or full-room DoD. QA disables events, so Black Tiger
combat, cutscenes, items and door/story progression remain unverified.

Late stationary intervals held 60.1–60.6 FPS for both actors; maximum late
reported ticks were 33.36/33.18 ms (Chris/Jill). Whole manual sessions including
startup peaked at 3917.51/3910.82 ms; intervals emitted after texture-ready peaked
at 85.63/101.99 ms. Texture-upload tick maxima: 8.31/4.94 ms. The first interval
after readiness may include preceding load work.

| Actor | Walk duration | Full-session frame max | Emitted-after-ready max | Texture-upload tick max |
|---|---:|---:|---:|---:|
| Chris | 137.51 s | 918.25 ms | 118.59 ms | 5.28 ms |
| Jill | 143.30 s | 908.26 ms | 119.26 ms | 6.55 ms |

Maxima include startup, captures and forced camera changes. They are wall-clock
presentation intervals, not GPU execution times, and do not certify strict
16.7 ms pacing. See PROFILE_TIMING_SCOPE_20261022.md.

The paired rigs are byte-identical. Verified cache: 4,702 triangles, one light,
618,944 bytes; offline cold bake 605.975 ms, variant cache hit 56.2446 ms. All 26
frozen variant entries (16 unique owner files) and finite corner values match.
Nineteen focused lighting/export/deployment tests, Windows cross build, platform
boundary and diff checks pass. This candidate changes no runtime code. The
installed gameplay executable, configuration and accepted hall are preserved.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30c-lighting-v1/{preflight.json,source-camera-evidence.json,
native-v1-rejected.json,native-reviewed.json,performance.json,validation.json,
installation.json}. Captures are preserved losslessly as PNG with exact
PPM-header/hash restoration records; incomplete controls remain separate from
acceptance evidence. The mansion and whole-game goal remain incomplete.
