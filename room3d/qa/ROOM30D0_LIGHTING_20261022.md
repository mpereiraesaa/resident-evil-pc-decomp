# Straight underground passage — lighting component review

ROOM30D0/30D1, owner handoffs #122/#130; final cave-stack-v2 materials.
Lighting-only change, no owner geometry/material/collision/navigation edits.
Installation is separately receipted. Full-room DoD and story remain open.

Five HD RC30D0–4 references and all five real RDT cameras per variant inspected.
Three existing caged lanterns provide near-white warm pools on olive stone,
with dim neutral ambient between them. The three point samples sit 150 units
toward the room, on each existing radius-150 globe's front surface. Source count
and GPU shader remain unchanged; no added fixture or heavier shadow pipeline.
The current warm hall is unchanged.

The initial centre-source candidate cast broad cage bars across the opposite
wall. A CPU position comparison and seven-image native probe guided the local
placement change. Opposite-wall projections diminish; hard near-fixture ceiling
and cage shadows remain. This is a point-source approximation, not artifact-free
area lighting. No blanket shadow-system or full-room acceptance is claimed.

## Verification

Frozen inputs: 32 variant entries / 19 unique owner files. Paired final rigs
are byte-identical and match the canonical committed profile. Exact 32-bit bake
checks key, full logical payload checksum and finite corners. Final cache
ca41c2e0-66ef2311: 4,180 triangles, three lights, 1,380,320 bytes; CPU cold bake
2333.12 ms, paired warm hits 56.6845/55.4866 ms.

Both final native sessions completed 48/48 commands: five fixed mesh-camera
views and six free lamp/board/door/corridor views per actor. Diagnostics per
actor: 15 fixed-camera lock rows, 12 free unlocked rows. All 22 final native
images inspected; actual variants and executable hashes bound.

Both earlier centre-source walks completed 28/28 fixed and modern targets,
zero findings/void/missing-camera/mesh errors. Their 22 selected images were
also inspected. Movement evidence is reused only after verifying byte-identical
geometry and unchanged runtime source; the sole profile difference is +150 z
for each of the same three sources. Their frame metrics remain labelled v1,
not a final-profile walk benchmark. Final review has 44 images across those
explicit phases. Events are disabled in QA; door/item/story interaction remains
unverified. No geometry change warrants repeating the movement test here.

Nineteen focused lighting/export/deployment tests, platform boundary, diff check
and Windows build passed after merging main bba2788. No runtime code changes.
The five-file guarded install checks owner preimages, final rigs/provenance,
reviewed image/report hashes and source/geometry reuse, preserving executable,
config, hall shader and all owner files, with backup.

## Timing and remaining limits

Final stationary intervals: both actors 60.1–60.6 FPS; maximum frame ticks
Chris 33.28 ms, Jill 33.60 ms (initial candidate 33.24/33.56 ms). These samples
show no material frame-rate regression; they do not prove strict 16.7-ms pacing
or a statistical GPU-performance equivalence.

Final manual whole-session maxima 3918.85/3919.64 ms; intervals emitted after
texture readiness 95.51/81.39 ms; upload ticks 7.34/5.96 ms. Earlier v1 walk
whole-session maxima 919.96/919.20 ms; emitted-after-ready 141.97/118.29 ms;
upload ticks 7.52/7.25 ms; durations 138.19/147.09 seconds. Whole-session values
include boot/legacy video, loading, forced camera changes and captures. The
first interval emitted after readiness can overlap preceding loading. Present
gaps are not GPU time. See PROFILE_TIMING_SCOPE_20261022.md.

Flat rock outlines, repeated/coarse stone scale, less moss than the reference,
simplified board/doors/lanterns and hard near-fixture shadows remain. Native
coverage is sampled, not every possible free-camera ray. No full-room movement,
interaction/story, material-polish or overall game-goal completion is claimed.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30d-lighting-v1/{native-reviewed-final.json,native-variant-final.json,
validation.json,installation.json}; final manual/performance and paired bakes
under emitter-probes/150. Initial v1 evidence stays distinct and uninstalled.
