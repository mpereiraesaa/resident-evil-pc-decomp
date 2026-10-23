# Packed mip generation: private candidate — 2026-10-23

The cache-miss path previously held decoded PNG pixels, a vector of all mip
levels and the packed upload/cache payload simultaneously. The candidate
writes the chain directly into the final packed vector, avoiding that extra
full-chain copy. The legacy MarniBuildMipChain reference remains unchanged.
No cache format, filter rounding, source identity, worker count, upload budget
or graphics API change. Existing warm-cache reading is unchanged.

Private branch room3d/43-packed-mips, based on main74a6c4e. Not activated on
main or installed into the play folder. Complete Windows link uses unchanged
main objects plus the private TextureCache.cpp object; the helper asserts
that it is the sole production source difference and leaves root PE unchanged.
Candidate PE SHA256 `d49404c579185fbd8e9d5870be8c76c1111e0d80463bdd666fe79d933cbddb34`.
Native cold-load / cancellation and room-transition observation still pending.
This ledger does not claim a native frame-time or room-entry improvement.

## Verification

32-bit reference parity on1x1,1x137,137x1,3x1,67x39,1031x769 covers every mip
byte and dimension, cold/warm/repaired/unwritable/disabled cache paths, preview
selection and deterministic cache publication. Separate 32-bit tests pass for
cache corruption/bounds and concurrent publication, worker supersession,
bounded publication and shutdown. Platform boundary and diff checks pass.
Full private Windows cross build/link passed.

## Actual 4K probe

One real4096-square PNG, `room40b0-planks-wall.png`, SHA256
`e57c0bdab7b98bd767f0645359dd4ed797044bd04b955094b6c7edfacc919686`. Built baseline/candidate with identical32-bit g++
-O2 flags. Three runs each, alternating baseline,candidate,candidate,baseline,
baseline,candidate, no GPU. Full prepared payload89478484bytes; both
XXH32 fingerprints match on all runs (1634351414,470310348).
RSS is process residency, not total game virtual-address usage or VRAM.
Timing has host variance; no speedup claim from these small CPU samples.

| Path | Version | Preparation ms (3 runs) | Median ms | Peak RSS KiB (3 runs) |
|---|---|---|---:|---|
|Cache disabled|baseline|[468.052, 553.471, 545.624]|545.624|[255308, 255504, 255508]|
|Cache disabled|candidate|[524.843, 527.11, 523.879]|524.843|[168304, 168468, 168308]|
|Fresh cache publication|baseline|[975.449, 907.061, 937.57]|937.570|[255660, 255668, 255668]|
|Fresh cache publication|candidate|[855.669, 946.436, 917.617]|917.617|[190608, 190656, 190632]|

Fresh cache publication also produced the identical complete cache SHA256
`8bfa2f5c2ee6330e73c4d35ce42410886eb0061bc6aca422d563c3b5a237c011`
on all six runs. Each output was hashed and removed before the next run;
installed game caches were not overwritten by the comparison.

The isolated cache-disabled peak fell by about85MiB; cache-publication peak
fell by about63MiB. Actual peak savings depend on texture dimensions,
compression, concurrent workers, existing allocator state and other game work.
Keep two production workers; this does not establish safe four-worker usage.

Reusable probe/measurement/build helpers in
build/local-qa-tools/packed-mips-current. Completed per-run outputs, temporary
cache files and harness executables removed after recording this evidence.
Only the candidate PE remains as the active input for the next native check.
