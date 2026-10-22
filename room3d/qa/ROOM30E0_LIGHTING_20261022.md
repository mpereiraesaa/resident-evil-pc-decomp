# Underground save room lighting candidate — 2026-10-22

Private ROOM30E0/30E1 candidate, not installed or accepted yet. Owner handoff
#123, main b13fdfd. Both HD views RC30E0–1 and original item-box view RC30E2 were
reviewed at native size. The RDT has four camera records: 0–2 are room views;
3 is the owner's existing typewriter UI backdrop, inspected separately and
excluded from 3D lighting acceptance.

The existing desk lamp supplies a warm directed pool on the typewriter and
table. The existing overhead helper approximates weak cool diffuse spill,
not another physical lamp. No fixture, geometry, material, collision or
navigation edit; accepted point-light path, no experimental hall shadows.

The paired rigs are byte-identical. Verified cache: 3,582 triangles, two lights,
958,400 bytes; offline cold bake 1306.7 ms, variant hit 56.3364 ms. All 22 frozen
variant entries (14 unique owner files) and finite corner values match.
Nineteen focused lighting/export/deployment tests pass. The first Chris manual
session completed 32/32 commands; its seven native images were reviewed, showing
warm desk illumination and dim cool grey stone. Flat regular rock outlines,
fine crack material differences and simplified furniture/typewriter/item-box
detail remain. This is not full-room DoD acceptance.

Jill manual review, both normal-paced movement walks, Windows build and guarded
installation remain pending. QA disables events; save, item-box, item pickup,
door and story interactions are unverified.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30e-lighting-v1/{source-camera-evidence.json,preflight.json,
partial-native-reviewed.json,pipeline-runner.json,walk-runner.json}.
