# Plane-aware fog composition candidate

Private, not installed. This improves GPU cost, but the deer-room performance
gate still fails: the clean 1280x960 repeat measured 59.1/56.0 FPS in the two
fixed views, versus the earlier 59.4/55.0. Minima were 58.8/50.2 FPS and maximum
CPU entry-to-Present intervals 37.41/33.75 ms. All 11 commands passed and the
workload monitor observed zero competing active jobs. These are component
checks; global pacing, gameplay and active-SMAA performance remain open.

The reduced fog pass now chooses an explicit full-resolution texel centre.
Previously its sampling coordinate could lie on a full-resolution pixel
boundary, making the sampled depth inconsistent with a predicted receiver.
Composition can also match a reduced sample against a local reciprocal-depth
plane. Four full-resolution neighbours validate that plane before it is used;
derivatives run before divergent branches. Original depth matches remain
valid, and unmatched/thin surfaces retain their original four exact marches.
Light count, source power, static/actor shadows, scattering strength, dust,
HDR, exposure and bake formats are unchanged.

The dense 64-source GPU component test reduced fallback pixels from 33,631 to
567 and composition time from 0.912 to 0.582 ms. Both versions compose the same
reduced fog image in this benchmark. Maximum display-space error against the
full reference was 0.000739 and its 99th percentile 0.000303. Full-size images
were reviewed. This benchmark alone does not establish game performance.
The native slow-view composition interval improved from about 1.86 to 1.31 ms;
room shading still takes about 11.3 ms.

`tools/check_modern_fog_gpu.py` now covers dense 64-source point/spot/partly
blocked rigs as well as the original three cases. Its depth input is quantized
to D24 precision before the RGBA16F fog reduction. Six cases at 1280x960 and
six at 641x363 pass the foreground, one-pixel-thin, clear-background, alpha,
scalar/UBO and HDR error checks. The dense full-size reference, candidate and
difference images were reviewed. Windows and Linux builds, all nine DXBC
checks, the platform boundary and 30 affected tests pass. Full committed-tree
validation and final room/free-camera regressions remain pending.

Private evidence is under `build/mansion/game-goal-10c/fog-plane-prototype/`
(GPU results, shaders, build receipts and binaries) and the sibling
`room208-lighting-play-960/` (`actual960-plane-perf-1-*`). Current play and QA
both request SMAA1 but lack its supporting HLSL asset; effective SMAA is off.
No result here proves the frame rate with active SMAA.
