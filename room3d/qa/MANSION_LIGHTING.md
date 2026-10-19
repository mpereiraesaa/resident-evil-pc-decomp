# Mansion lighting rollout checkpoint

The modern renderer is on main from 3062931/2dcaf86. This follow-up expands
it to 32 sources and authors profiles for all 44 non-empty mansion source
layouts. Returns and character variants share these physical profiles:
88 room layouts, 176 OBJ/rig names, 1,184 exported source records in the
isolated snapshot. This is authoring coverage, not visual acceptance.

## Implementation

- Resolve the builder's explicit lamps, sconces, wall lamps, individual
  chandelier bulbs, object lamps, lamp posts and windows, at the proper level.
- Room-family darkness, warm sources, cool inward window light, fixed exposure,
  haze and restrained flicker; per-room and per-fixture overrides.
- Shared profiles for the dining, main-hall and right-stair storeys, translated
  with the physical model. Returns and Jill aliases preserve the same rig.
- Build/export/install carry `.lights` and fixture provenance automatically.
- Frozen deployment staging retains OBJ, materials, textures and navigation
  hashes. The play folder has not been changed by this checkpoint.
- Shade/glow emission supplies bloom and excludes lit glass from static blockers.
  Flicker evaluates once per frame, with range/facing/cone culling before costly
  per-pixel shadow sampling. Header dependencies now invalidate Windows objects.

ROOM1020 disables a duplicate emitter inside a brass gooseneck lamp neck;
its measured source under the shade remains. ROOM10D0 disables an old virtual
fill outside a wall; the two actual sconces remain. The four nominal slots
1100, 1190, 2000 and 20C0 contain four-byte empty RDT stubs and are excluded.

## Evidence and limits

Local evidence is under `build/qa/mansion-atmosphere/` in the primary repository.

- `staged/snapshot.json`: isolated 176-variant dependency manifest. The four
  right-stair fixtures use the previously verified complete shared model from
  `build/qa/modern-lighting/fixtures-final`, rather than mismatched installed
  lower/upper models. This does not accept their remaining geometry defects.
- `staged-audit.json`: all 44 source rigs parsed by the actual renderer BVH;
  no source outside physical bounds or immediately enclosed in opaque hardware.
- `gpu32-complete/results.json`: real NVIDIA-driver moving capsule shadow,
  fixed-exposure local HDR bloom, light 31 matching light 0, and occlusion from
  the last atlas row. Three backend shader pipelines link.
- 140 focused Python tests, 32-bit parser/BVH/atlas/AO/flicker checks, seven
  DXBC cache/source bindings and the platform boundary check pass. Windows and
  native 32-bit Linux builds pass.
- `native-cohort1` and `native-cohort2`: initial 17-layout/51-frame light
  inspection; all stops reached and all full-size 854x480 images reviewed.
  Nearby placement precedes three views at each room's inspection point; these
  are not normal movement, combat, full-room or cutscene tests. Raw/PNG pixels
  and staged dependencies are bound in their review records.
- Backend comparison caught an outdated Linux Room3D object: those initial
  Linux runs did not contain the latest inferred shade emission. A full clean
  Linux rebuild replaces that binary. `clean-linux-cohort` and
  `clean-d3d11-cohort` then completed 1010/1080/1060/2030: both terminal 0,
  smoke passed, all 12 stops reached each, all 24 full-size captures reviewed.
  Their `lighting-review.json` files bind raw/PNG pixels and all staged
  dependencies. Lamp-glass emission now matches. The paired RGB mean absolute
  difference is at most 0.203/255; this is a component comparison, not a visual
  quality score or proof that a small visible defect is acceptable.
- `windows-cohort1`: first 15 D3D11 stops reached and captured; the parent runner
  ended with status 143 before gallery placement/postprocessing. Gallery stops
  were blocked and have no valid capture. `windows-gallery-retry` and
  `native-cohort3` also ended 143. Preserve these as incomplete runs; do not
  count them as passes. Postprocessing the first run does not repair its scope.

The ROOM1080 dotted ceiling was minification aliasing in the GL sampler, not
modern shadow noise: it reproduced with modern lighting off and with detail
grain disabled. `ApplySampler` now matches D3D11's point-mip selection instead
of sampling level zero only. `linux-point-mips` then completed both 1080 and
1010 (six reached stops, six full-size images reviewed, smoke passed); the
ceiling is clean. Paired RGB mean absolute difference is at most 0.091/255.
`sampler-fix-comparison.json` and the run's dependency/pixel review bind this
comparison. No raw captures were deleted. Shadow-atlas GLSL sampling also now
uses explicit level zero, matching HLSL; the atlas is depth data, not albedo.
The real-driver moving-shadow/bloom/light-31/last-atlas-row gate passes again
in `gpu-explicit-lod/`. Windows and native 32-bit Linux builds pass.

Open visual findings: hall hardware casts harsh finite-resolution shadows;
ROOM1010's first inspection view is constrained against a near wall;
art-derived textures still contain baked shading, and existing room geometry
and material defects remain. No full mansion, combat, Jill, return-visit or
cutscene playthrough acceptance, and no final play-folder installation yet.


## User-requested pause — 2026-10-19

Checkpoint only; mansion lighting remains incomplete and is not installed.
All owned game/capture processes were stopped before pausing.

- Reviewed another 27 source layouts (81 captures) in
  `mansion-source-1f-rest` and `mansion-source-2f-rest`. ROOM2100 view 1 is
  wall-obstructed and cannot establish room visibility.
- Captured all 44 Jill return layouts (132 captures) in
  `mansion-return-1f-jill` (staged-v2) and `mansion-return-2f-jill` (staged-v3).
  Both completed, but their images still need visual review.
- Corrected stale ROOM7010/7011 physical geometry in staging from ROOM2010;
  all 44 source/return pairs now have matching geometry, materials and rigs.
  ROOM7010 reading title now correctly says left stairs.
- Added a public snapshot verifier and guarded installation planner with
  source/destination hash binding, backups and rollback. Four deployment
  tests pass. No real installation was applied.
- `staged-v3` verifies all 176 variants and its C++ BVH audit finds no source
  outside the room or embedded in opaque hardware. The read-only
  `install-plan.json` refers to v3 and MUST be regenerated after final tuning.
- `staged-v4` additionally disables synthetic optical glow for invisible
  terrace fills and calibrates ROOM2040 sconce energy independently of its
  old baked-light compensation. These changes await final image review.
  `mansion-final-tuning-chris` and `mansion-final-tuning-jill` were stopped at
  the user's request; inspect their logs and captures before crediting any
  result. No final tuning images have been accepted.
- Indoor helper-light halos remain an investigation item; no global glow
  change was made. Normal story/cutscene handoff, combat readability, final
  installed runtime checks and broader return-image review remain pending.

Resume from the frozen snapshots under `build/qa/mansion-atmosphere/` in the
primary repository. Preserve earlier evidence. Do not apply the old v3 plan
or claim a completed mansion-wide visual acceptance.
