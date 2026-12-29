# Packed mip generation: memory and native verification — 2026-10-23

The cache-miss path previously held decoded PNG pixels, a vector of all mip
levels and the packed upload/cache payload simultaneously. The candidate
writes the chain directly into the final packed vector, avoiding that extra
full-chain copy. The legacy MarniBuildMipChain reference remains unchanged.
No cache format, filter rounding, source identity, worker count, upload budget
or graphics API change. Existing warm-cache reading is unchanged.

Validated privately on room3d/43-packed-mips, based on main74a6c4e.
The activation receipt is below. The private complete Windows link uses unchanged
main objects plus the private TextureCache.cpp object; the helper asserts
that it is the sole production source difference and leaves root PE unchanged.
Candidate PE SHA256 `d49404c579185fbd8e9d5870be8c76c1111e0d80463bdd666fe79d933cbddb34`.
Native cold-cache preparation is verified below. Cancellation is covered by
the32-bit worker harness; connected-room transitions are not newly claimed.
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
The private candidate PE was retained only through the native check below
and removed with the completed staging afterwards.

## Native cold-cache check

Both Chris and Jill completed30/30 commands on the candidate PE, each
starting with its own absent texture-cache directory.14 files were published
per actor; all14 match each other and the installed production cache byte for
byte. All25 frozen owner inputs remain hash-identical. All12 captures
(two fixed/four free per actor) inspected full-size, no white placeholder
textures after readiness. Existing simplified fittings, repeated timber,
actor occlusion and the small red floor triangle near Jill remain as in the
prior source-profile review; no room-fidelity or gameplay sign-off here.
NVIDIA1280x960,SMAA/interpolation,QA_TURBO0.

| Measurement (ms) | Chris | Jill |
|---|---:|---:|
|Whole-session maximum|3919.210|3919.740|
|Emitted maximum after lighting-ready|309.120|347.840|
|GPU weighted mean after lighting-ready|2.788|2.625|
|GPU sample maximum after lighting-ready|11.006|14.343|
|Idle maximum excluding first rolling window|26.330|21.020|

After-lighting-ready includes texture preparation/streaming, captures and
view switches; first rolling window may straddle earlier work. Twelve-second
post-capture idle interval between commands29/30 excludes its first rolling
window. An unrelated CPU test subset overlapped part of this session. No
matched native speedup, steady walking or frame-pacing acceptance is claimed.
Cold texture readiness still takes seconds and remains performance work.

chris: [33.16, 25.0, 18.63, 26.33, 18.91, 18.65] idle maxima; 5040 GPU samples.
[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=58.6 ms render_calls=3
[room3d] texture stream ready: 14 full textures, failures=0 render_calls=275 elapsed=4859.5 max_tick=6.79 allocate=0.02 rows=4.38 publish=0.01 ms

jill: [33.25, 19.94, 20.72, 20.12, 18.12, 21.02] idle maxima; 4980 GPU samples.
[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=58.8 ms render_calls=3
[room3d] texture stream ready: 14 full textures, failures=0 render_calls=245 elapsed=4336.9 max_tick=5.77 allocate=0.03 rows=3.67 publish=0.01 ms

Cache-file SHA256 values verified for both actors and installed cache:

- `rgba-v3-059675b7-cc40c3a5-00cfc698.bin`: `85215b9f7db72d87a8d1192396443ab52827d737f8ba39109b1dce2b929d5de4`
- `rgba-v3-17425aca-f67188ef-0003b25b.bin`: `397edb2ad8ab66cbb040e530c4e4b8934451062d77135075286a2321cf8be0fa`
- `rgba-v3-575d0139-20ed9e3c-00b2abe0.bin`: `8dd8a021861a0972590e59731cb04fee9575e4fc0a103003f0d0a239acfa5344`
- `rgba-v3-6f1a0675-24d7cb9f-0008ad46.bin`: `e86d482380cf574b54ab898144e38d363da318b2e63455d090ef4efd75fa3905`
- `rgba-v3-765f989d-6baaa585-0010d862.bin`: `7e63100d62cf44fd99ca15b20481b1d9c7c22d74ea898ab5738ffb5c28144a00`
- `rgba-v3-7c68fa36-67a3d81c-0001a813.bin`: `7dbea719e04e49e1ea05b3f801676b6fff019da4eb821732101da90f9b53928d`
- `rgba-v3-86adb938-e2fac291-003406af.bin`: `e17157505554ae44871d84cf1f74fa0ca9f685974f1ea2a7e480dad355a4a669`
- `rgba-v3-966c3b2b-3f7f1870-00035b27.bin`: `db50b72f67f767f92bb661752976f9d6ccd6d5022c26bc4a97428c043d1d2dee`
- `rgba-v3-a40371af-400b41e0-00db5565.bin`: `5638ed11165661bafbdfd43536eb34d99b57647849464869e3ee1f009777ffca`
- `rgba-v3-af40cde5-80e7061c-00bbb1c0.bin`: `42117adf5e5a3d09a69a86241be971bafe626ce7067558eac8ac1906f390b658`
- `rgba-v3-bc4504a6-046c6f41-010b6ceb.bin`: `0e77d6cec83524156c2140181bc3e858591df85cef940fcaecbe4e24d56436f3`
- `rgba-v3-d1611d65-a89aa3e3-00a48dba.bin`: `7a5688a25aeb12d6cdf0f574f0a9c9730415b2497a402854124aaf5475680907`
- `rgba-v3-d7cfc414-44216852-00131652.bin`: `9fadcba57ce4199a0eb3c15d1259df1c1f54c8acd60fdec35dbe5f259a30ff1a`
- `rgba-v3-dddd5826-3d862b3b-00bdef6e.bin`: `8bfa2f5c2ee6330e73c4d35ce42410886eb0061bc6aca422d563c3b5a237c011`

## Main activation and installed executable

Fast-forwarded main to8b38935 after checks, private Windows link and native
cold-cache verification. Rebuilt the complete Windows executable from that
current main and atomically replaced only the installed executable, with
an in-memory rollback preimage. No backup folder retained. Source parity
with the tested private build was checked; PE hashes differ because the
Windows rebuild has a new timestamp.

Installed executable SHA256 `2debec6e6801bf404ca27047c3dd542fdce37437a210e2c1d639aede83ec4fb1`.

Completed native outputs, private caches, captures/logs, staged asset links
and private PE removed after recording this receipt. Installed game/cache,
canonical assets and reusable tools retained. This is a cache-miss memory
reduction, not completion of room loading, GPU residency or pacing work.
