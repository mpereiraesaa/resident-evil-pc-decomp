# Black Tiger room lighting candidate — 2026-10-22

Private ROOM30C0/30C1 lighting candidate; not installed or accepted yet.
Owner handoffs #120/#121, main b0a53ff including the corrected black-enamel
barrel hoops. All five HD references RC30C0–30C4 were reviewed at native size.
The actual RDTs have four gameplay cameras, 0–3. The additional HD image does
not make camera 4 selectable; the first incomplete manual run that requested
it was rejected and retained as a failed control. Corrected sessions use
separate v2 folders and require actual held/free-camera diagnostics.

There are no visible lamps in the art. Subdued neutral/olive ambient and the
existing central diffuse helper reveal the pale old silk and brown plank doors.
No fixture is added. No owner geometry, material, collision or navigation edit;
no experimental hall shadow path. The first native camera-0 observation shows
the intended subdued/readable lighting, but also clear existing appearance
limits: angular bare-rock walls, thin vein-like floor web around large black
cells and missing hanging silk masses. These have been reported to the owner
(#516); lighting review will not certify full-room DoD.

The paired rigs are byte-identical. Verified cache: 4,702 triangles, one light,
618,944 bytes; cold offline bake 605.975 ms, variant hit 56.2446 ms. All 26 frozen
variant entries (16 unique owner files) and finite corner values match. Nineteen
focused lighting/export/deployment tests pass. Both corrected manual reviews,
normal-paced character walks, Windows build and final installation remain
pending. QA disables boss events; story, combat, items and doors remain open.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30c-lighting-v1/{preflight.json,source-camera-evidence.json,
native-v1-rejected.json,native-v2-runner.json,walk-runner.json}.
