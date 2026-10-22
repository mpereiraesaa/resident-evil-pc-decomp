# Enrico room lighting candidate — 2026-10-22

Private ROOM30A0/30A1 candidate, not installed or visually accepted.
All eight HD references RC30A0–RC30A7 were reviewed at native size. Four
existing lanterns provide white-warm pools over olive stone, with dark intervals
at the hall end. No additional fixture, geometry or material is authored.

The paired rigs are byte-identical. The verified cache covers 8,578 triangles
and four lights (1,984,640 bytes); cold offline bake 3565.59 ms, variant hit
56.17 ms. All 22 frozen owner-input entries match installed files. These are
cache/preimage checks, not frame-pacing or visual acceptance.

The initial manual sessions completed their commands and logged eight camera
IDs, but QA released their fixed-camera locks and the screenshots did not
provide the claimed source views. Those sessions are rejected and preserved
as failed controls. See QA_MANUAL_CAMERA_LOCK_20261022.md. The corrected repeat
uses separate v2 folders, with sixteen held fixed-view inspections and four
unlocked free-view inspections required per actor, plus actual image review.
Both normal-paced movement walks remain pending as well.

Thirty-three focused QA/lighting tests, the 32-bit camera-lock regression,
Windows cross build, platform boundary and diff checks passed for the scoped
QA correction. No executable or room lighting has been installed. QA disables
Enrico events during observation; this does not certify the cutscene, story,
items or door progression. Flat wall outlines, coarse texture gaps and sharp
fixture shadows also remain subject to review; full-room DoD is not met.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30a-lighting-v1/{preflight.json,native-v1-rejected.json,
qa-camera-validation.json,native-v2-runner.json}.
