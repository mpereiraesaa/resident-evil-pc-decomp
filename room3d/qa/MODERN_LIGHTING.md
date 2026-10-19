# Modern lighting verification — 2026-10-19

The system and initial rig are opt-in. The play folder has not been changed.
All earlier Codex work was merged into main at `5cfb761` before this feature.
See `docs/MODERN_LIGHTING.md` for features, data contracts and current limits.

- Windows cross-build and native 32-bit Linux build pass.
- Shared parser/BVH/shadow-depth/AO invariants pass in a 32-bit executable.
- 80 focused Python reading/projection/rig regression tests pass.
- Seven HLSL programs compile; generated DXBC caches match their source and are
  embedded in the Windows executable used by the final native test.
- All four GLSL pipelines (room, dense model, legacy packet and HDR post-process)
  compile/link on the NVIDIA RTX 3060 driver.
- Real-driver numeric test: centre radiance 0.176547 before a caster,
  0.004715 in its shadow, 0.176547 when moved away.
  HDR bloom spreads locally; a distant black region remains black.
- Final native Windows **and** Linux sessions: smoke pass, actual camera
  transition, four room variants, all ten component stops reached/captured per
  backend. All twenty 854×480 images were directly reviewed at full size.
- The paired native images differ by at most 0.1129 mean sRGB levels per channel
  (0–255 scale). Animation/flicker/dust timing may differ; this is backend
  comparison, not a visual-quality score.
- Mesh, 43 material maps, navigation, light rigs, actor, executable, raw image
  and lossless PNG dependencies were verified. Only the twenty reviewed raw
  duplicates were pruned. PNGs, hashes, logs and original results remain.

Evidence: `build/qa/modern-lighting/final-review.json`, `native-final/`,
`linux-final/` and `final-gpu-invariants/`. Both test executables are preserved
inside their session directories with their actual hashes.

Earlier trials are retained honestly: v1/v2 upper-only smoke checks lacked a
classic-camera transition; the first wider walk could not reach its window
stop. Early Linux startup lacked EGL, and its first gameplay attempt received a
Windows-style QA-plan path. Those runs are not counted as final passes.
Receiver-plane comparisons removed the earlier grazing-wall shadow banding;
fixture reach/strength and ambient/exposure were reduced after full-size review.

The checks use Chris, nearby placements and short QaMode walks. Whole-room
acceptance, combat readability, Jill and later cutscenes require further play
review. Dynamic shadows use capsules, not exact animated mesh silhouettes.
Static geometry shadows are rebuilt at visit load. Existing rail/fixture/art
geometry defects remain open; no room acceptance claim follows from these checks.

The latest executable also passed a three-view legacy control with
`RE1_MODERN_LIGHTING=0`: no modern atlas was built, all stops were reached,
the camera-transition smoke passed, and the original baked appearance was
directly reviewed. Its reviewed raw duplicates were losslessly verified/pruned.
Evidence: `build/qa/modern-lighting/legacy-control/review.json`.
