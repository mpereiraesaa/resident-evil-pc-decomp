# Straight underground passage lighting candidate — 2026-10-22

Private ROOM30D0/30D1 candidate, not installed or accepted. Owner handoffs
#122/#130, final cave-stack-v2 materials, baseline main 3e31b17.

All five HD RC30D0–4 references inspected at native 1280×960. Three existing
hand-built caged lanterns provide near-white warm pools on olive stone; dim
neutral ambient retains readability between them. Five real RDT cameras per
variant. No added fixture, owner geometry/material/collision/navigation edit,
executable or hall change. Existing accepted point-light renderer only.

Owner inputs frozen: 32 variant entries / 19 unique files. Paired rigs exported
from canonical profile; paired offline bake passed: 4,180 triangles, three lights, cold 2323.31 ms,
variant cache hit 58.0952 ms; cache 3642a45e-0b184a0c. Finite corners and frozen
owner hashes verified. Nineteen focused lighting/export/deployment tests plus
platform boundary/diff check passed. Chris completed 48/48 commands; eleven native images inspected (five fixed
mesh-camera plus six free views). Fifteen fixed-camera diagnostics are locked,
twelve free diagnostics unlocked. Lamps, board, doors and corridor readable;
large hard lantern-cage shadows on wall/ceiling remain an open lighting issue.
This is not an artifact-free lighting sign-off. Jill native session and both
normal-paced walks remain queued/running under the shared GPU lease. Native plan per actor: five fixed mesh-camera views, six free lamp,
board, door and corridor views. These must be inspected before acceptance.
Both-character normal-paced walks, timing review, final tests/Windows build
and guarded lighting-only installation remain pending.

Known owner limits: flat rock walls, stone less mossy than reference. Actual
story, door/item interaction and full-room DoD remain unverified.

Evidence root: build/room3d-publication/43/build/mansion/game-goal-10c/
room30d-lighting-v1/{frozen-inputs.json,source-camera-evidence.json,
reading-sources.json,hd-review-00.png,hd-review-04.png,active-job.json}.


## Follow-up: front-glass point approximation (private)

Both original v1 manual sessions completed 48/48 commands; all 22 images were
inspected. Settled final intervals 60.1–60.6 FPS; max ticks Chris/Jill
33.24/33.56 ms. Hard cage projections remain, so v1 is not installed or accepted.
Both v1 normal-paced walks completed 28/28 fixed and modern targets, zero
findings, void/missing-camera/mesh errors. Selected walk images are prepared but
review remains pending; do not treat counts alone as appearance acceptance.

CPU probes move the existing three points 90 or 150 units toward the room,
inside/tangent to their radius-150 glass globes. No source-count, shader or owner
geometry change. At 150, opposite-wall deep geometric shadow fraction drops
from 19.48% to 3.56%, while ceiling deep-shadow fraction rises from 9.59% to
16.25% as shadow shifts toward fixtures. These are diagnostic planar visibility
fields, excluding material, AO, ambient, actors and tone mapping, not native
brightness or performance proof.

Seven front150 Chris A/B images inspected: opposite-wall cage bars diminish,
ceiling shadow pattern changes and near-fixture hard shadows remain. Selected
provisionally for a full both-character trial, not sign-off. The canonical
private candidate now has offset [0,0,150] for its three existing lanterns.
Original v1 staging remains immutable. Full five-fixed/six-free views per actor
are running in emitter-probes/150, bound to their own executable manifest.
Final native review, frame times, tests/build and guarded installation pending.
