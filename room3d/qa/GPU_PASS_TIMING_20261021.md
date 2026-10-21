# Modern renderer GPU timing diagnostic

Private renderer candidate; not installed or on main. `RE1_GPU_PROFILE=1`
enables D3D11 timestamps around setup, opaque depth, room shading, models,
low-resolution source scattering, fog composition, tone mapping, UI and SMAA.
An eight-slot ring polls completed queries with DONOTFLUSH. Unavailable results
stay pending; a full ring skips measurement. It never busy-waits or flushes for
profiling. Disjoint/invalid clocks and out-of-order timestamps are discarded.
The option is off by default and changes no rendering equations or draw order.
The implementation follows Microsoft's [timestamp query contract](https://learn.microsoft.com/en-us/windows/win32/api/d3d11/ne-d3d11-d3d11_query).

Windows build, platform-boundary check and nine existing shader-cache checks
pass. Native Wine/D3D11 on the RTX 3060 Laptop completed 11/11 commands with
zero observed active competing workloads. Valid per-pass timestamp reports
were collected in both fixed views at 1280x960 with the HD graphics mod.
Evidence: private `build/mansion/game-goal-10c/room208-lighting-play-960/`,
`gpu-profile-split-build.json`, `gpu-pass-split-review.json`, native receipts
and process/lease audits. These measure GPU timestamp intervals, including
any command-submission gaps, not pure GPU busy counters or display scanout.

The slow view spends about 11.3 ms in room shading, 0.21 ms in its depth
prepass, 0.95 ms on models, 0.88 ms calculating reduced-resolution fog and
1.9 ms composing it. This supports investigating fog-composite fallback cost;
it does not prove a proposed optimization correct or fast.

Two diagnostic limitations are explicit. First, the initial supposed
scattering-off control changed effects[1], which is dust. Its receipts now
identify it as invalid for a scattering-cost conclusion. A corrected fog[3]=0
control completed its commands, but four observations of a competing targeted
unit test exclude its whole-session timing. Second, both the current play
folder and private native fixture request SMAA1 but lack smaa/SMAA.hlsl, so
effective SMAA is off. They match the present install; this does not verify
performance with active SMAA. Supporting-asset installation is coordinated
with the room owner before the next current-main renderer install.

The actual-settings performance gate remains failed at 59.4/55.0 FPS.
Full-quality fog and all 64 physical source samples remain required.
