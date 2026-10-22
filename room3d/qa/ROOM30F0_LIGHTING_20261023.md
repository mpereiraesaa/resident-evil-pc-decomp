# Second boulder passage lighting candidate — 2026-10-23

Private ROOM30F0/30F1 candidate, not installed or accepted. Owner handoffs
#124/#130, final cave-stack-v2 materials; baseline main 4cf7b1d.

All eight original USA reference backgrounds inspected at their native 320×240
source size using the inset-aware batch background loader. No HD replacements
or visible lamps; the reading has no physical fixture sources. Both RDT
variants expose eight real camera views.

Five diffuse yellow-green helpers cover the long north/south corridors,
item-door pocket and east bay. Ambient/exposure/tint match the first boulder
passage's approach. These represent diffuse illumination, not new physical
fixtures. Existing point-light renderer; no owner geometry/material/collision/
navigation, executable, hall or shader change.

Frozen inputs: 24 variant entries / 15 unique owner files. Paired rigs exported
from canonical profile. Paired offline bake passed: 5286 triangles, key d41b904f-d5101194;
cold 2144.50 ms, paired warm hit 55.4976 ms. Frozen inputs and finite normal/AO
payload validated. Nineteen focused tests and platform boundary passed. Native
review running and both normal-paced walks queued. Plan per actor:
eight fixed mesh-camera views plus four free views of the item chamber door,
raised east doorway, south door and north boulder end. Actual images and normal-
paced walks must be reviewed; tests/build and guarded installation pending.

Known owner limits: flat rock wall outlines, two fixed/one modern blocked
waypoints in its 41-target baseline walk (sampling may differ here). Raised
north/east doorway fit needs observation; boulder events are disabled in QA,
so the real dodge/traversal/story and full-room DoD are unverified.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30f-lighting-v1/{source-camera-evidence.json,original-reference-board.png,
reading-sources.json,frozen-inputs.json,active-job.json}.
