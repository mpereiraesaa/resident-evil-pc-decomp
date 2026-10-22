# Second boulder passage lighting component — 2026-10-23

ROOM30F0/30F1: reviewed diffuse cave lighting on owner handoffs #124/#130,
final cave-stack-v2 materials. Five diffuse yellow-green helpers cover the
north/south corridors, item-door pocket and east bay. All eight original USA
backgrounds were inspected through the inset-aware loader; no HD replacements,
visible lamps or reading fixtures. Helpers represent diffuse illumination;
no physical lamps were added. Existing renderer/shader; hall unchanged.

Frozen inputs: 24 variant entries / 15 unique owner files. Paired canonical
rigs match; cache d41b904f-d5101194, 5286 triangles, five lights, 2219840 bytes.
CPU cold bake 2144.50 ms; paired warm read 55.4976 ms. Finite normal/AO payload
and owner preimages checked. Full logical atlas checksum is guarded by installer
(active five lights, capacity64; omitted trailing rows reconstructed white).

Both-character manual inspections passed 52/52 commands each. Eight fixed
mesh-camera and four free views each; 24 locked fixed diagnostics and eight
unlocked free diagnostics each. All24 images actually reviewed. The final free
pose faces a stone corner: boulder appearance is reviewed in fixed views only.
Both normal-paced walks: 23 targets each, 21/23 fixed and22/23 modern; target0
blocked in both, target22 blocked only in fixed mode. Both have zero findings,
void frames, missing modern cameras or mesh errors. This is not full movement
acceptance. Eleven selected walk images per actor reviewed, including all
blocked-target observations:46 reviewed native images in total.

Manual stationary late intervals:60.1–60.6FPS both; max tick37.61ms Chris,
33.45ms Jill. Whole-session maxima3916.93/3918.54ms; emitted-after-ready maxima
131.58/131.89ms; upload maximum tick7.00/7.17ms. Walk whole-session maxima
941.11/917.70ms; emitted-after-ready197.88/284.26ms; upload7.42/4.45ms;
walk duration130.61/134.94s. Boot/video/loading/capture/switch overhead remains
in those broad maxima; no strict16.7ms budget claim.

Existing asynchronous D3D11 timestamps enabled for walks, with no renderer
change. Each actor returned65 windows/3900 samples after target load. Measured
GPU mean2.920/2.885ms, sampled max6.958/4.013ms Chris/Jill. Mean room pass
1.559/1.562ms and SMAA0.532/0.532ms. Queries exclude CPU, presentation/vblank
wait and asset preparation, and do not measure every frame. Four staged material
maps per session are4096x4096 and byte-identical to frozen installed inputs.
Full-resolution streaming finishes without failures before the reviewed holds.
Earlier512px log entries describe startup previews, not reduced QA assets.
These measurements cover the streamed4K maps, but do not prove strict16.7ms
pacing or full-room/story acceptance.

Actual source/return variants, executable hashes and exact staged geometry,
rig, camera and projection files bound to reviewed evidence. Nineteen focused
lighting/export/deployment tests, platform boundary, diff check and Windows
cross-build passed after merging main a59e901. Installation is lighting-only:
two rigs, two provenance files and one shared cache, guarded owner hashes and
backup; executable/config/materials/hall stay unchanged.

Remaining: flat/repeated stone and coarse legacy dynamic boulder/door-slab
textures; raised east threshold; blocked routes; actual boulder dodge/traversal,
door/item/story interactions and full room DoD. This completes only the reviewed
lighting component, not those unresolved requirements.

Evidence: build/room3d-publication/43/build/mansion/game-goal-10c/
room30f-lighting-v1/{installation.json,preflight.json,native-reviewed.json,
native-variants.json,performance.json,gpu-profile.json,validation.json,
full-resolution-texture-verification.json}.
