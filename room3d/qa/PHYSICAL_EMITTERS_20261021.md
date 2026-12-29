# Fixture emitter and renderer component checks — 2026-10-21

Status: renderer groundwork. No hall profile, room, cache or executable installed.
The selected B profile keeps its existing source layout. The 64-emitter hall
experiment is rejected for production pending shadow/performance work.

## Changes

- Source capacity 64, generated into shared HLSL/GLSL from the CPU constant.
- Production GL room, dense-model and projected-model paths use a 4496-byte
  std140 lighting block. Dense vertices retain a small separate camera uniform.
- Opt-in sconce `emitters = "geometry"` resolves individual candle/globe centres,
  conserving fixture intensity, colour, range, radius, flicker and phase.
- Fully shadowed sources skip capsule/BRDF work. Disabled scattering or zero
  extinction skips the four volumetric shadow marches.
- Unchanged rigs with up to 32 sources can verify/reuse historical raw caches.
  Compact storage omits unused white light rows; decoded data and old files
  are preserved. Changed/corrupt caches use the ordinary worker bake.

All 44 committed mansion point rigs, extracted from main 2efb98e, export
byte-identically with the new authoring code. No profile silently enables
individual emitters. Radius still controls optical glow, not an area shadow map.

## Validation

800 Room3D Python tests pass (650.513s). Latest 25 targeted authoring/deployment checks and
updated 32-bit parser/bake regressions pass, including raw-v1 migration,
compact round-trip, invalid row length, corruption, cancellation and lifetime.
Final Windows/Linux builds, platform boundary and seven DXBC fingerprints pass.

RTX 3060 checks exercise source 63 and its last atlas row, match std140 and
individual-uniform rendering, verify dense vertex world coordinates/normals,
retain actor/static occlusion and continuous PCF, and verify volumetric blockers
and disabled scattering. Shared GLSL SHA256: `ee43a53606027f13271b7533cb13b51062f09a9830b6ab19aee006a6c3c487ca`.

Native Windows fixed-view scenarios complete 11/11 commands. Their selected
full-size images are reviewed. Native ELF/GL64 gallery checks complete 9/9;
final actor close-up checks at a clear lower-hall floor location complete 9/9,
with both full-size views reviewed. Earlier portrait fixtures were too close
to obstacles/stairs and are not body-clearance evidence. These component tests
freeze actors and do not establish normal gameplay, stairs or room acceptance.

## Steady frame measurements

Same frozen gallery mesh, B fixture energy, 1280x720, private Wine prefix and
NVIDIA GPU. Each view holds for 22s after capture; the first two profiling windows
are discarded. Loading/streaming, captures and transitions are excluded.

| Case | Camera 0 FPS median | Camera 0 max ms | Camera 2 FPS median | Camera 2 max ms |
| --- | ---: | ---: | ---: | ---: |
| old32-point26 | 46.3 | 27.14 | 60.2 | 36.46 |
| candidate64-point26 | 46.2 | 30.47 | 60.1 | 28.82 |
| candidate64-physical64 | 20.4 | 136.76 | 34.9 | 47.39 |
| culled64-point26-quiet | 48.7 | 27.00 | 60.2 | 33.14 |
| culled64-physical64-quiet | 23.0 | 49.90 | 37.2 | 37.82 |
| culled64-physical64-no-scatter | 60.1 | 32.18 | 60.2 | 32.94 |

The two unmonitored culled runs overlapping the other agent's ROOM1080 QA are
excluded from comparison. The repeated `-quiet` runs observed no foreign game
process. Frame maxima still include host/presentation variability. This is fixed
camera rendering under modern presentation, not a modern-follow/combat benchmark.

The source-scattering-disabled case is deliberately incomplete and marked
DO_NOT_INSTALL. It isolates the four per-fragment fog marches as the dominant
remaining cost; it is not an acceptable lighting change. A cheaper GPU fog pass
must preserve the scattering contribution. Multiple point emitters improve some
fixture shadows but leave large hall wedges/bands; full hall sign-off stays open.

## Cache evidence

Native reuse of unchanged 26-source rigs completed in 488.9/584.0ms without BVH,
shadow or AO work. The final compact codec was then verified on the actual
160,390-triangle gallery cache: migration709.481ms off thread/offline;
20,281,664 -> 17,922,368 bytes (2,359,296 bytes saved).
Every corner and original atlas byte is identical, added rows are white, and the
legacy file remains unchanged. A one-light/two-triangle regression stores less
than 1 MiB while retaining the full decoded atlas; the historical raw fixture is
larger than 12 MiB. GPU memory still uses the complete atlas.

Private receipts, full-size images and monitor logs live under worktree 43's
`build/mansion/game-goal-10c/`. This report accepts the component changes only;
all 20 remaining owned mansion rooms, the material conversion of 2070, all-game lighting
handoffs and both-character story playthroughs retain their full requirements.
