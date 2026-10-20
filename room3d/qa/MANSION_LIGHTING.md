# Mansion lighting rollout and validation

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


## Resumed rollout — 2026-10-19

Synced with main 6beee7f, retaining the updated hall's twin-globe sconces,
medallion rugs, mouldings and panelled doors. `staged-v5` freezes the current
play-folder rooms plus the previously verified complete right-stair models
and corrected ROOM7010 physical alias. Its public verifier checks all 176
variants; the renderer BVH audit checks all 44 physical source layouts with
no outside or immediately embedded light sources.

Synthetic optical coronas are disabled in all mansion family profiles. Point
positions used for room fill must not appear as lamps floating in the air.
Visible glass/shade emission still supplies HDR bloom; haze, dust, flicker,
finite coloured pools, material response, static geometry shadows and moving
actor shadows remain enabled. ROOM2040 uses its independently calibrated
sconce energy rather than the old baked-light strength compensation.

Evidence under `build/qa/mansion-atmosphere/`:

- The pending v4 terrace/corridor fixes were reviewed at full size in both
  character/source and return variants (18 images).
- Both earlier Jill return runs now have reviewed overview sheets (132 images
  across all 44 return layouts). These are reduced-size overview reviews,
  explicitly not full-size detail acceptance; they exposed the helper coronas
  and old ROOM7040 overexposure corrected by v5.
- `resume-v5-jill-linux`: 11 selected return layouts, all 33 stops reached,
  all 33 full-size images reviewed. This includes the latest lower/upper hall,
  dark storage, indoor fill sources, warm corridor and both exterior layouts.
- `resume-v5-chris-d3d11`: five source layouts, all 15 stops reached and all
  15 full-size images reviewed, including both latest hall storeys. Their rigs,
  geometry/material identities, raw/PNG pixels and executable hashes are bound
  in each run's `lighting-review.json`.
- `resume-v5-story-d3d11`: normal title/dialogue keys (including a normal-key
  rearm after slow loading), original scripted animation/camera lock, then
  unlocked modern view in ROOM1050. No control teardown or debug warp.
  Three captures reviewed; the first scripted shot shows a floor crop and
  establishes no actor/framing quality acceptance. A broader camera capture
  run follows separately.
- `resume-v5-combat-chris`: normal aim/fire input after explicit enemy/player
  fixture placement. Ammo 50 -> 48, targeted zombie health 40 -> 22, two
  logged hits. Both captures reviewed: target is partly occluded by a column,
  so this establishes partial-target readability and firing only.
- Windows and native 32-bit Linux builds pass; 14 lighting/deployment Python
  tests and platform boundary checks pass. No renderer/shader changes were
  needed for the final profile tuning.

The QA startup handshake now waits for actual gameplay teardown acknowledgment
when that fixture hook is enabled. The initial placeholder-room trace can occur
before slow title/room loading completes, expiring debug-menu inputs too soon.
The story observer uses only normal keys, supports a longer timeout and captures
separate scripted cameras rather than crediting one floor crop as scene review.

Remaining visual limits: finite-resolution lamp-hardware shadows are harsh;
ROOM2100/7100 inspection view 1 is wall-obstructed; original textures retain
baked shading, and existing geometry/material defects remain. These checks
are lighting/component coverage, not a whole-game or whole-room quality pass.
Installation receipt and production-folder smoke results are recorded below
once the guarded apply and final runtime checks finish.


Guarded v5 installation completed: 44 physical sources / 176 variants,
275 changed files, all installed hashes verified. Backup/rollback receipt:
`build/room3d-playtest/backup-20261019-171424-mansion-lighting/receipt.json`.

`resume-v5-story-cameras-d3d11` passes with seven reviewed captures: five
scripted camera states (including the initial floor crop), visible actors in
the same lit hall, then two modern follow-camera captures in the dining room.
No fixture teardown/warp is used. The first Jill combat run completed but was
column-obstructed: ammo 50 -> 48, enemy HP unchanged. This is firing/occlusion
coverage, not a successful hit/readability check. Its follow-up and the actual
production-folder diagnostic smoke were interrupted when the user flagged the
test-window pauses; neither is credited as a pass. Production config stayed
byte-identical. All visible test windows were stopped.

The user then explicitly requested a performance pass, including suitable
threading/GPU work. Rollout remains incomplete pending that pass. An offscreen
instrumented hall run measures ~14,095 ms synchronous CPU shadow tracing,
~129 ms BVH build and ~1,155 ms normal adjacency, before vertex AO finishes.
This confirms a render-thread loading stall. Navigation fingerprint checks also
unnecessarily instantiate the full visual room. Performance fixes and fresh
runtime checks are required before calling this deployment final.


## Performance follow-up

The blocking bake has been moved to a single isolated/cancellable worker and
content-bound cache; decoding has two bounded workers; POT mip generation is on
the GPU. Startup validates its camera before loading room assets, and navigation
hash checks no longer instantiate room graphics. PNG scanline allocation and
Huffman/LZ decoding were optimized with byte-parity/bounds regression coverage.
See `docs/MODERN_LIGHTING_PERFORMANCE.md` for thread ownership, cache format,
validation and the remaining cold-asset cost.

Evidence in `build/qa/mansion-atmosphere/`:

- `performance-cold-cancel`: enters the right stairs while hall work is pending;
  stale work is superseded. Correct 85,479-triangle room completes its 7.4 s
  uncached bake with 447 render calls while preparing; all three stops reached.
- `performance-warm-linux` and `performance-warm-d3d11-v2`: all three hall stops
  reached in each, all six full-size captures reviewed. Both consume the same
  portable native-generated cache; final lighting is retained. Windows resumes
  about 60 presented/s after its asset-load interval.
- `performance-warm-d3d11` (without v2) was stopped: hidden-window activation was
  missing. It is not a pass. The explicit internal activation fix is exercised
  by the succeeding v2 run.
- `lighting-cache-v5/cache-manifest.json`: all 44 offline source bakes, verified
  on readback, bound to source OBJ/rig and cache hashes (~581 MiB). The headless
  baker reproduces the actual runtime hall cache key exactly.
- `gpu-corona-skip/results.json` retains all moving-shadow/bloom/light-31 gates;
  `gpu-mips/results.json` compares actual GPU mips against CPU RGBA box filtering.

Final executable/cache installation and production-folder smoke are recorded
below after the last PNG optimization build. Earlier interrupted production
smoke remains an explicit non-pass.

### Performance release installation (2026-10-19)

Source commit `8aa4a6f` is on main. Linux and Windows 32-bit builds pass, as do
15 focused Python checks, 168 generated Deflate cases, concurrent real-texture
PNG parity, cache/cancellation/reference shading, stair revision and mip tests.
The platform boundary check passes; seven cached shader programs match source.

The guarded performance plan changed 45 files (executable plus 44 caches),
retaining the v5 authored rooms. Receipt:
`build/room3d-playtest/backup-20261019-180326-mansion-lighting/receipt.json`,
status `installed_verified`. All 2,343 planned destination hashes were rechecked
with zero mismatches. Installed executable SHA256:
`324892f88208ceaa08466bfe19923c17d14171ad51651a823328cd8b00b703f3`.

`performance-final-jill` exercises the final decoder build over two return-room
IDs. All six full-size captures were reviewed and bound to frozen geometry,
materials and rigs. Final hall model/material preparation is 7.8–8.1 seconds;
cached preparation is 64–66 ms, with 46–84 ms render-thread buffer uploads.
These fixture views do not establish normal traversal or combat acceptance.

`installed-v5-performance-smoke/result.json`: **passed** in 42.14 seconds using
normal new-game inputs from the actual play folder, installed executable and
unchanged 1280×960/SMAA/interpolation/mod configuration. Diagnostic capture is
1280×960, reviewed full-size: actual hall geometry/character and local lighting
present, `modern_lighting=true`, camera mode `modern`. Configuration bytes are
unchanged. This is a startup smoke, not an end-to-end playthrough or uninterrupted
FMV/frame-pacing certification. Hall mesh/material preparation was 8,827 ms;
cache read/preparation 65.5 ms; initial/final uploads 70.8/55.3 ms.
All owned test processes stopped. Ordinary intro/mansion playtesting by the user
is still needed for subjective atmosphere, motion and broader gameplay coverage.

### Room texture streaming follow-up (2026-10-19)

User rejected the remaining nine-second room load. The new lossless source-bound
texture cache includes filtered previews and complete mip chains, prepared before
installation. Two persistent workers prepare full textures; the render thread
uploads bounded row chunks while drawing, then replaces stable preview handles.
The original simulation/scheduler is unchanged. See
`docs/MODERN_LIGHTING_PERFORMANCE.md` for measurements and tradeoffs.

All 474 distinct texture images/mip chains (1,306 PNG references) are verified,
with no resolution reduction in completed textures. Final GL and D3D11 fixture
runs have twelve full-size reviewed/bound captures. Initial hall model/material
preparation is 0.74–0.76 s native and 1.13 s D3D11/Wine; full detail streams over
roughly 3–3.5 s while 163–166 render calls continue. Driver allocation still
peaks near 23 ms in GL; D3D texture updates peak near 7 ms. No zero-hitch or
whole-game playthrough claim. Guarded install/actual-play-folder smoke follows.

Final install: `backup-20261019-183545-mansion-lighting/receipt.json`, status
`installed_verified`, 476 changed files. `installed-texture-stream-v1` passed
using normal startup keys, actual installed mods/display settings and unchanged
configuration. The 1280×960 report image was reviewed full-size; lighting and
textures both report ready. Initial hall preparation is 1,252 ms versus the prior
8,827 ms; full-resolution streaming is 3,541 ms with 160 render calls and 5.73 ms
maximum texture-stream update. Owned cache/hall files received advisory eviction
before launch; no global cache flush. This does not certify uninterrupted FMV
playback, every frame time, traversal or combat. Ordinary user playtesting remains.

`texture-stream-cancel-check/cancellation-result.json` passes the deliberate
truncated-payload/PNG-fallback test: stale hall preparation is superseded and the
right-stair room reaches all three stops with fully ready textures, no failures.
The final cache verification and generated-data cleanup record is
`texture-stream-cleanup.json`; no authored assets, saves, WIP or captures deleted.


## 2026-10-20 — User-selected warm main-hall lighting (B)

The user selected candidate B after comparing matching native1280×720 hall/stair views. ROOM1060 now authors that exact approved rig: warmer readable ambient, stronger/wider lamp spill, controlled cool window light and fixed exposure1.65. All26 original sources retained. ROOM2030 inherits with its existing6800Y translation; both characters and6/7 returns follow the same physical lighting. No geometry, surface maps, navigation or shader changes.

781 Room3D tests, Windows build and platform boundary pass. Frozen eight-variant identity/cache checks pass; native lower/gallery runs complete9/9 steps each with verified cache hits, and all four frames are directly reviewed. Existing coarse upper static-shadow edges/bands remain a renderer limitation; this does not claim new whole-room/gameplay acceptance. Exact selected profile, images, limits and installation plan: `room3d/lighting/candidates/hall-20261020/selected-B.json`.

Warm B deployment: source `3b385f89a857b0ccf657100126e365530fde891b` on main; guarded install changes18 lighting/provenance/cache files across8 variants, with all216 planned targets independently rehashed. Two verified precomputed caches installed; geometry, maps, navigation and installed executable unchanged. Backup `backup-20261020-190721-mansion-lighting`. Receipt: `selected-B-deployment.json.gz` beside the selected report. Disposable native copies/raw captures and duplicate staging removed after verification; committed PNGs, source profiles, manifests and production assets retained.
