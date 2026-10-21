# Conservative actor-shadow culling candidate

Status: private renderer candidate, not on main or installed. It improves the
ROOM2080 fixed-view measurement by about 5%, but that room still fails its
steady-frame gate. This was not the complete deer-room performance fix. The later prepass plus
HLSL unroll reaches 60.1 FPS in both views; see OPAQUE_ROOM_PREPASS_20261021.md.

The original soft capsule shadow remains unchanged wherever an actor could
intersect a light ray. Before evaluating it, project the finite light segment
into XZ and find its minimum distance to the actor's vertical axis. The capsule
and its penumbra fit inside a cylinder of radius `1.3 * radius + .015 * rayLength`.
Only rays outside that cylinder are rejected; one additional world unit makes
the rejection conservative against float rounding. All actors, physical light
samples, static PCF taps, source fog and material shading remain enabled.

`tools/check_modern_capsule_gpu.py --out DIR` compares the actual production
shader against the previous capsule equation on a real GPU. It covers 0, 1,
2 and 8 actors, self receivers, short and vertical rays, and dense near-actor
samples. On the RTX 3060 Laptop, 2,097,152 comparisons were identical, including
13,963 shadowed samples in the one-actor case. An alternating GPU benchmark
of the capsule component improved from roughly .313 to .211 ms; its output
images are identical. These component timings do not predict whole-frame rate.

Validation so far: Windows and Linux builds pass; nine regenerated DXBC caches
verify; platform boundary passes; the production lighting and deferred-fog GPU
gates pass, and all seven generated diagnostic images have been reviewed.
Native Windows deer-room commands pass 11/11. Both fixed frames were reviewed.
Its complete timing session had zero observed competing workloads. Camera 0/1
medians improved from 42.3/41.45 to 44.2/43.45 FPS; maximum CPU entry-to-Present
intervals were 32.84/40.34 ms. These are not scanout timings. The same 64-node
rig, frozen geometry/materials and texture caches were used.

Native Linux completed 24/24 commands across two fixed and three free views;
all five full frames were reviewed. Its wrapper reports exit 143 after writing
the successful receipt, so the receipt and images prove the visual component,
not clean wrapper termination. Twenty-nine lighting/authoring tests pass.
The clean fd65a49 snapshot subsequently passed 806 Room3D tests plus all 29
affected tests, platform boundary and nine-bytecode verification. Main
publication remains pending the further renderer work described in
OPAQUE_ROOM_PREPASS_20261021.md. Current main/play remain unchanged. Private evidence is under
`build/mansion/game-goal-10c/room208-lighting/`, especially `capsule-production`,
`capsule-performance-review.json`, `capsule-build.json` and the build/GPU logs.

A different squared receiver-plane comparison was investigated and rejected:
it matched 2.1 million GPU samples after adding a rounding-boundary fallback,
but its component benchmark was 43% slower. Its source and bytecode were
restored before this capsule candidate was built. Two no-source-fog attribution
runs also remain excluded because another GPU workload overlapped them; their
results are not accepted performance evidence or proposed install profiles.
