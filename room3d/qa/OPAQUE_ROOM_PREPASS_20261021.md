# Opaque room visibility prepass candidate

Status: private, not on main and not installed. The combined prepass and
four-tap HLSL unroll reach 60.1 FPS in both deer-room fixed views at 1280x720.
That is a component result only. The actual play setup is 1280x960 with SMAA,
frame interpolation and the optional HD graphics pack; its clean performance
repeat failed the steady-rate gate (59.4/55.0 FPS). Final merged-main regressions and publication checks remain
pending; the lighting handoff remains open.

The room shader outputs the game's linear view-depth itself. Hidden surfaces
can consequently execute the complete lighting calculation before the late
hardware depth test. The new optional prepass records opaque room depth in an
R32F colour texture, using its own D24 depth attachment. The regular render
keeps its original depth buffer, depth outputs and draw order. A shader check
skips expensive lighting only when a fragment is behind the recorded surface
by more than 4e-7 depth units, exceeding D24 quantization error. Hidden fragments
retain their original depth output/test. All texture, bump and receiver-normal
derivatives execute before the conditional lighting branch.

Both backends use the same shader equations and the same opaque-only selection:
blend disabled and depth writes enabled. Optional allocation failure preserves
the complete original path. The prepass is enabled for lit modern worlds with
at least 16 source samples. Classic rendering retains the original path.
`RE1_TEST_FORWARD_ROOM=1` disables it for diagnostic comparisons. At 1280x720,
the two extra 32-bit attachments use about 7.4 MB; no scene/cache ABI changes.
All 64 physical samples, PCF taps, actor shadows, material shading and fog remain.

`tools/check_modern_room_prepass_gpu.py --out DIR` runs the actual production
room vertex and fragment shaders. Seven cases compare enabled/disabled output:
single layer, both depth orders, different coplanar materials, partial coverage,
depth rounding ties and a translucent overlay. They include a textured bump
surface and an actor shadow. All seven base-prepass images were bit-identical;
the two saved full images were reviewed. On the RTX 3060 Laptop the eight-layer
case improved from about 8.3 to 2.8 ms. This is a component benchmark, not a game
frame-rate guarantee.

Base-prepass Windows source check: 11/11 native commands, two full fixed frames
reviewed. Runtime explicitly logged the 1280x720 prepass. The entire timing
session had zero observed competing workloads. Camera 0/1 medians were
59.5/54.8 FPS, versus 44.2/43.45 before this prepass. Maximum CPU entry-to-Present
intervals were 35.87/25.04 ms. These are not scanout timings, and the second view
still fails. Native Linux completed 24/24 commands across two fixed and three
free views; all five full frames were reviewed, with the prepass log confirmed.

Windows and Linux builds and the production lighting GPU gate pass for the base
prepass. Nine regenerated DXBC caches verify. Full 806-test validation passed
for the preceding capsule-cull commit fd65a49, not this new prepass. Final full
publication checks remain pending.

A further HLSL four-tap unroll is under evaluation. The four tap indices use
nonnegative bit operations instead of signed division/modulus, with the same
bilinear weights and receiver-plane comparisons. GPU parity against fd65a49
covered 2,097,152 shadow samples with zero differences. Its Windows build passes;
the latest production-room GPU gate also verifies D24 attachments and matches
all seven images exactly. Its first native timing run overlapped another full
test suite and is excluded.
A subsequent isolated repeat completed 11/11 commands with zero competing
workloads: camera 0/1 medians 60.1/60.1 FPS, minima 60.1/60.0 FPS, maximum CPU
entry-to-Present intervals 31.86/33.16 ms. This passes the fixed-view component,
not whole-room gameplay or global frame-pacing sign-off. The shader compiler
emits different bytecode, so performance is being measured rather than assumed.

A same-executable control run completed its commands but overlapped another
GPU job during the second timing hold; that timing is excluded. A no-source-fog
cost diagnostic subsequently ran clean at 60.25/60.1 FPS with the base prepass;
it remains diagnostic only and must never be installed. The accepted unroll
repeat retains the full fog. All timings in this report are 1280x720 and omit
the play folder's optional `build/hd-graphics` mod path. They do not establish
performance at the user's actual settings. A stencil
classification prototype was rejected because it did not reduce shading cost.

Evidence is private under `build/mansion/game-goal-10c/room208-lighting/`:
`prepass-build.json`, `prepass-performance-review.json`, production GPU results,
full PNGs, native receipts and build logs. Both frozen base-prepass binaries are
retained independently of mutable build outputs. No geometry or materials were
changed by this renderer work. The owner subsequently darkened the door
material in main 70f47f8 (#91); the actual-settings fixture was refrozen from
that install. Its first run completed 11/11 commands and both 1280x960 images
were reviewed, but its workload audit did not distinguish queued GPU jobs, so
its timing is excluded. The repeat records kernel lock owners/waiters and
separates verified blocked texture generators from active competing work.
Actual-settings evidence is under the sibling `room208-lighting-play-960/`.
The owner's cloth/head limitations remain explicit.

Later timestamp profiling found that both the play folder and private fixture
request SMAA1 but lack its supporting HLSL asset, so effective SMAA is off in
both. These results match that present install, not an active-SMAA target.
See GPU_PASS_TIMING_20261021.md for the diagnostic and remaining scope.

The corrected actual-settings repeat completed 11/11 commands with zero active
competing-workload observations. It explicitly loaded HD skin/misc overrides and
logged a 1280x960 prepass. Camera 0/1 medians were 59.4/55.0 FPS, minima
57.8/54.8 FPS, maximum CPU entry-to-Present intervals 50.77/31.12 ms.
`actual-play-perf-2-review.json` records the failed gate. This result supersedes
the 720p component result for installation decisions. A separate private
source-scattering-off diagnostic is measuring remaining cost with the same
executable and actual settings; that reduced-effect rig is never an install
candidate. Full-quality source scattering remains required.
