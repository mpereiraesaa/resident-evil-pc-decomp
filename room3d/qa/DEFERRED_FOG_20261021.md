# Deferred source fog: renderer validation

Status: renderer published on main 8a1a83f and installed with backup after
fresh current-main native checks. Corridor lighting handoff #84 is installed;
whole-game pacing and hall shadow fixes remain open.

The four source-scattering marches now run in a quarter-width/height RGBA16F
pass after opaque room geometry and actors. Depth-aware reconstruction rejects
background samples at foreground edges and runs the original marches exactly
where a thin surface has no matching low-resolution sample. The result joins
HDR colour once, before existing bloom and tone mapping. Material lighting,
extinction, ambient fog and optical glow remain at full resolution. D3D11 and
OpenGL both keep the complete forward path if optional resources are unavailable.
`RE1_TEST_FORWARD_FOG=1` selects that path for comparisons.

The selected B hall profile, geometry, materials and energy are unchanged.
The 64-source hall remains a private diagnostic fixture: this renderer change
does not solve the hall's physical shadow wedges or authorize that profile.

## Native performance

RTX 3060, 1280x720, same executable SHA256
`003207a336ba5f7215fae0c36805ff2b658aa5066be5bbca3059f44bb2be0e53`,
same gallery mesh SHA256
`803d6f0b0e5b8e7af797af85351416b903dd379ea84443b56849b1f8dfb53c57`.
Frozen actors, two fixed gallery cameras, 22-second holds. Discard the first two
profiling windows after each screenshot; retain nine two-second windows/view.

| Camera | Forward median FPS | Deferred median FPS | Forward max CPU present interval | Deferred max CPU present interval |
|---|---:|---:|---:|---:|
| 0 | 23.1 | 60.2 | 49.37 ms | 29.01 ms |
| 2 | 37.7 | 59.9 | 37.92 ms | 44.43 ms |

The deferred run had no competing-agent workload observations. A deer unit
subset overlapped forward startup only: its last observation was
02:28:14.569 UTC; first measured capture was 02:28:39.320 UTC, about 25 seconds
later. The expanded one-second process monitor recorded no competing workload
from the first capture through the final receipt, with an additional two-second
guard. The full forward session is explicitly **not** classified quiet; both
measured holds are clear. Audit, original PPM timestamps, receipts, monitor
records and statistics are preserved under
`build/mansion/game-goal-10c/fog-pass-prototype/isolated-performance-results.json`
and the corresponding `physical-perf-*-isolated-quiet*` files. Earlier rejected
runs remain rejected.

Frame pacing remains open: `Profile_Frame` samples entry to `Present`, so these
are CPU presentation-submission intervals, not display scanout timestamps.
The pose renderer submits midpoint/current scenes per 30 Hz simulation tick;
GPU/presentation timing must distinguish display hitches from queued submission.
Camera 2 has 434/1080 measured intervals over 25 ms,
worst p99 39.23 ms and maximum 44.43 ms. This is a substantial GPU-cost
improvement, not whole-game smoothness or follow-camera gameplay acceptance.

## Correctness evidence

- Production GPU shader gate: scalar/std140 parity at 4512 frame bytes,
  RGBA16F depth, thin foreground exact fallback, background and alpha preserved,
  point/spot/static occlusion and HDR bloom. Point tone error maximum 0.000654,
  p99 0.000477. Full deferred/difference images reviewed.
- 32-bit parser/layout and bake/cache tests pass. Transient pipeline flags and
  framebuffer dimensions leave current and legacy cache keys unchanged.
- Both backends build; all nine DXBC programs verify. Native actual64 hall:
  OpenGL lower/gallery 9/9 each, D3D lower 9/9, full images reviewed and active
  composite logs confirmed.
- Unchanged selected-B26-source D3D lower/gallery, deferred and forced-forward:
  four runs, 9/9 each; both full views per run reviewed, atmosphere preserved.
- ROOM10A Chris and actual Jill return: 39/39 each, all five fixed views and both
  free views reviewed. Actual classic mode: 30/30, all five art views and lit
  switchback reviewed; no modern fog over the classic background. Real Z/V
  inventory: 7/7, full menu and world-return images reviewed.

Private evidence is in `fog-pass-prototype/`, `hall-shadow-aligned/`,
`hall-physical-emitters/` and `room10a-lighting-area/` under the same build root.
Committed snapshot 4557abe passed 804 Room3D tests in 392.688 seconds,
25 affected lighting/deployment tests, platform-boundary checks and the Windows
build. Linux and Windows runtime code is unchanged by this report. Publication
follows the latest-main merge and these gates; installation is recorded separately.
ROOM10A timing views 1/2 were repeated after overlapping runs were excluded.
All five measured views now hold median 60.1–60.2 FPS, maximum CPU presentation
intervals 25.28–34.46 ms. Details and startup-versus-measurement audit are in
ROOM10A0_LIGHTING_20261021.md. Whole-room gameplay/performance remains open.

Fresh current-main Windows build SHA256:
`5ff5681dc9b548c17288ef367049936d5d6e7aeb7d7f58201ea8141f4a22d71b`.
This exact file passed both selected-B hall storeys, 9/9 commands each; all
four full images were reviewed before executable-only installation. Backup:
`backup-20261021-025637-exe-fog-8a1a83f`. Eight hall rig hashes remained identical.
The lighting transaction afterward retained that executable and installed only
10A/60A aliases/cache. Receipts are in the private evidence directories above.
