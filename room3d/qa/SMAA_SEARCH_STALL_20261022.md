# Bounded SMAA search candidate

ROOM3071's 19-stop QA walk repeatedly stopped after modern waypoint 12,
at player x13295/z17721, under Wine/NVIDIA at 1280×960 with SMAA enabled.
The transport's mesh-loaded smoke result remained true even though the walk
summary said `done=false`; installation must check the walk summary itself.

A private QA-only watchdog captured the waiting main thread. Its stack held
the return address immediately after the DXGI swap-chain Present call in
MarniDX::Present. This identifies where the CPU waited, not the internal
compiler/driver cause. Original room scripts were not rewritten or guessed.

Controlled checks on the frozen owner geometry and five-light profile:

- Clearing private startup/menu retries did not remove the stall.
- Normal QA pacing (`RE1_QA_TURBO=0`) did not remove it.
- Disabling interpolation alone did not remove it.
- Disabling SMAA alone, with interpolation retained and normal pacing,
  completed both passes in 128.74 seconds.
- The bounded-search shader, with SMAA and interpolation enabled and normal
  pacing, completed both passes in 128.73 seconds. Wine's debug-string log
  explicitly confirms `SMAA 1x enabled`, rather than a compile-error fallback.
  Both completed runs reached 17/19 fixed and 16/19 modern stops, with the
  same 2/3 blocked routes, three divergences, no automated geometry findings,
  no reachable void frames and no mesh errors. These collision limitations
  prevent a full-room walkability sign-off.

The change adds integer iteration bounds to the six SMAA searches, preserving
the original endpoint and edge tests, all sampling coordinates, thresholds,
lookup textures and the HIGH preset. Diagonal searches keep the existing
preset maximum. Horizontal/vertical searches allow the preset maximum plus
one for float32 endpoint rounding. A private float32 arithmetic check over
all pixel centres at 15 common dimensions and four search presets covered
120 cases / 238192 searches: no converged original search exceeded that bound.
This arithmetic check is not a GPU compiler or whole-image parity claim.

The bounded run clears the reproduced stall; the precise driver/compiler
failure behind the original floating-point searches is not established.
The existing D3D source adapter's implicit-sampling substitutions are unchanged.
SMAA is loaded from the runtime `smaa/SMAA.hlsl`, so a corrected executable
alone would not update an installed copy of the shader.

Evidence lives privately in
`build/room3d-publication/43/build/mansion/game-goal-10c/room307-lighting-v1/`:
failed walks, `jill-hang-symbolized.txt`, private watchdog source/disassembly,
normal/no-interpolation/no-SMAA controls, `walk-jill-bounded-smaa`, and
`verify_smaa_bounds.json`. Both-character turbo repeats completed with
SMAA confirmed active (60.48/64.59 seconds); six native old/bounded/late
views were reviewed without obvious quality loss. The post-change suite
passed all 901 tests, Windows build and platform-boundary checks passed.
A private copy of the accepted installed executable also completed Jill's
normal-paced walk in 128.74 seconds with the corrected shader and SMAA active.
That verifies a shader-only runtime update without replacing the accepted
executable, configuration or hall lighting. Installation receipts are kept
privately, with a backup of the original shader.
