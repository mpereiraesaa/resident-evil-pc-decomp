# Underground save room lighting review — 2026-10-22

ROOM30E0/30E1 lighting component selected after both character walks and native
image review. Install scope: both rigs, both provenance files and one shared
cache, backed up with owner-input and executable/config guards. Owner handoff
#123; baseline main b13fdfd. Both HD views RC30E0–1 and original item-box view
RC30E2 were reviewed at native size. RDT cameras 0–2 are room views; camera 3
is the owner's existing typewriter UI backdrop, inspected separately and
excluded from 3D lighting acceptance.

The existing desk lamp provides a warm directed pool on the table/typewriter.
The existing overhead helper approximates weak cool diffuse spill, not another
physical lamp. Neutral ambient keeps surrounding stone readable. No new fixture,
owner geometry, material, collision or navigation edit; accepted point-light
path, no experimental hall shadows.

The first candidate was too dark and blue around the desk. Source comparisons,
including corresponding left-wall patches, prompted brighter neutral fill.
The patch statistics support the visual observation, not an albedo-isolated
brightness measurement: geometry and materials differ from the art. The revised
v2 profile preserves lamp strength/positions and the two-light count, and reuses
the byte-identical visibility cache. Earlier v1 rigs, observations and metrics
are preserved separately; final acceptance uses the repeated v2 sessions only.

Both v2 manual sessions completed 32/32 commands, all six fixed-view inspections
per actor at lock=1, four free-view inspections at lock=0. Capture diagnostics
also preserve ownership: nine fixed and eight free diagnostic rows per actor,
including inspections and captures. Fourteen manual images were reviewed at
native 1280×960: three room views plus four free desk/item-box views per actor.
Seven selected walk images per actor were also reviewed: all four forward
waypoint views and three reverse views. Total: 28 selected v2 native images,
SMAA/interpolation enabled, matching executable hashes. Logs confirm Chris
loaded room30E0 and Jill room30E1 in both manual and walk sessions.

Both normal-paced walks reached 4/4 sampled waypoints in each camera mode,
zero blocked/diverged routes, findings, reachable/unreachable void, missing
modern-camera samples or mesh errors. This is sampled movement coverage, not
proof of every route or interactive action. QA disables events: saving, the
item box, pickups, doors and story remain unverified.

Remaining appearance limits: flat regular rock outlines, fine crack/material
differences from the art, simplified furniture/typewriter/item-box detail,
and chair/item-box placement not refitted by the owner. Native views also show
stippled typewriter paper. CPU inspection confirms opposite-winding paper quads
at identical positions with different baked corner colours. A depth conflict is
likely, but no native A/B has established the cause. A concrete six-unit closed
paper-leaf proposal was sent to the owner (#519), not applied to source or rooms.
This lighting component does not certify an artifact-free room or full DoD.

Late stationary intervals held 60.1–60.6 FPS; maximum late reported ticks were
33.17/33.21 ms (Chris/Jill). Whole v2 manual sessions including startup peaked
at 3909.31/3920.97 ms; intervals emitted after texture-ready peaked at
96.99/295.11 ms. Upload tick maxima: 7.48/6.59 ms. The first interval after
readiness may overlap preceding load work.

| Actor | Walk duration | Full-session frame max | Emitted-after-ready max | Texture-upload tick max |
|---|---:|---:|---:|---:|
| Chris | 45.49 s | 909.77 ms | 127.83 ms | 7.08 ms |
| Jill | 51.47 s | 994.24 ms | 133.99 ms | 7.19 ms |

Maxima include startup, captures and forced camera changes. They are wall-clock
presentation intervals, not GPU times, and do not certify strict 16.7 ms pacing.
See PROFILE_TIMING_SCOPE_20261022.md.

Paired rigs are byte-identical. Cache: 3,582 triangles, two lights, 958,400 bytes.
Original cold bake 1306.7 ms, variant hit 56.3364 ms; v2 reuses it with cache hits
59.4396/58.9162 ms. All 22 frozen variant entries (14 unique owner files) and
finite corner values match. Nineteen focused lighting/export/deployment tests,
Windows cross build, platform boundary and diff checks pass. No runtime code
changes; installed gameplay executable, configuration and hall preserved.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30e-lighting-v1/{preflight.json,native-reviewed.json,performance.json,
validation.json,native-variant-evidence.json,installation.json,
paper-coplanar-evidence.json,paper-leaf-proposal.patch}. Captures are preserved
losslessly as PNG with exact PPM-header/hash restoration records. Full-room,
mansion and whole-game acceptance remain open.
