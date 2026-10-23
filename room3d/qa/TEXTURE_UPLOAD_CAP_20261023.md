# Texture upload byte-cap study — 2026-10-23

## Controlled private build

`tools/build_texture_upload_cap_experiment.py` supplies Room3D.cpp to clang
on stdin, changing only the 8/32 MiB byte-cap literal. Root source and
executable remain unchanged; no source copy/backup or activation. Complete
private Win32 links pass. Fresh matched8/32 binaries differ in exactly TWO
.text bytes; every other PE section is identical. Fresh8 is source-equivalent
but not bit-identical to the old cached root object (text/relocations/unwind
metadata differ), so only the matched fresh pair is compared. Four-ms time
limit, one-MiB row chunks and two worker threads remain unchanged.

Source Room3D.cpp SHA256:
`a38ecfa914cfd1a197615e976c0df7036d05e70b0e35255fdb8a6b218f5be2ec`

8 MiB candidate: `1984b50f29be6106aa47d203dc41b817e8f77b669e1ded7afd2cb6f0def8b76a`

32 MiB candidate: `45e9c312019dd3d44576bbe01452fdb5805042b6231c03190a85ecf7d5134f44`

Frozen 23-map greenhouse: 56 input file hashes verified before/after each
job, same canonical warm texture/lighting caches. Four13/13-command jobs
completed, both actors, fixed2/5 then12-second idle; all eight images
reviewed. All23 full textures publish, zero failures. Same source mesh
1764f4545f661d115c33578f276d79c16cc97991017c244257d4d1dca8e375a4.
No appearance regression seen in these views. Old printed shield/round
boss, coarse repeated ivy/wood, flat plaster and conspicuously pixelated
fountain billboards remain; this is not room acceptance. The new sculpted
shield reading was not exported into this frozen comparison.

| Actor/cap | Full-texture ready ms | Render calls | Max upload tick ms | Whole-frame max ms | After-ready emitted max ms | Idle max ms | GPU mean/max ms |
|---|---:|---:|---:|---:|---:|---:|---:|
| cap32-v1-chris | 4881.4 | 182 | 8.18 | 3919.18 | 144.87 | 35.32 | 10.345/61.818 |
| cap32-v1-jill | 4884.5 | 178 | 7.23 | 3919.10 | 737.36 | 22.30 | 10.181/65.042 |
| cap8-v1-chris | 5702.5 | 239 | 6.83 | 3929.06 | 124.71 | 20.56 | 10.352/67.586 |
| cap8-v1-jill | 5729.1 | 235 | 5.57 | 3918.87 | 921.33 | 21.05 | 10.226/62.585 |

Observed full-resolution readiness is14.40%/14.74% shorter for Chris/Jill.
This is one run per actor/condition, not a general speedup guarantee.
Whole/post-ready/GPU windows include boot/captures; idle excludes the first
overlapping rolling window. Chris32 has a35.32ms idle outlier versus20.56
for8; upload maxima also rise from6.83/5.57 to8.18/7.23ms. Do not claim a
steady-frame-rate gate or no pacing regression from these runs. No new
whole-process Win32 memory-capacity measurement was collected. All source
images remain full resolution; no downscaling/quality downgrade.

## Decision and next work

Keep the byte-cap change private for now. Full-resolution readiness near
4.9seconds is still unsatisfactory and pacing/memory need stronger gates.
Claude #158 now authorizes Room3D.cpp BC7/cache/residency/timing integration
under those gates; no per-step source ACK wait is needed. Recover the existing
`room3d/43-bc7-cache` prototype e48d610 instead of duplicating it: earlier
ten-cache trials and bounded-source scan tests exist, but they predate the
current packed-mip path and did not prove safe32-bit capacity/default readiness.
Review/merge against latest main, regenerate complete eligible source caches,
verify both backend fallback/visual paths and actual memory/load/pacing before
activation. The residency prototype is also still separate/uninstalled.

No source/runtime/installed data change in this study. Controlled native
runner and active fixture hashes are preserved until review/cleanup, then
only reusable tools and this receipt remain.

Reviewed capture SHA256:

room10c0-native-cap32-v1-chris:
- gameplay-0006.ppm: `1b28333e95b5fa455a41f293c5a3a61cac594ccccad64f302fcfb416b3ff97c5`
- gameplay-0010.ppm: `925bfbb085535e486640dbf570bd74c94092aa3aa8a364c1734072cba7e67bd2`

room10c0-native-cap32-v1-jill:
- gameplay-0006.ppm: `02452baae5988f9434c96252be1df5af1fba2520191c52549c53612e4d87fc91`
- gameplay-0010.ppm: `1ff23d0f455f0203d4e97a61e5794676c17e23413aacd8012f2c469c7a6cd9ac`

room10c0-native-cap8-v1-chris:
- gameplay-0006.ppm: `30d8313eee038f6ff70f6f395d4c0678cfa054f11341de2c48b6a8642f155102`
- gameplay-0010.ppm: `a7e1c16f0b5ba66672b67ac3b0b2db3caafaf2b4c55557e2ce7bdb5b52536475`

room10c0-native-cap8-v1-jill:
- gameplay-0006.ppm: `f7ac65f4bd2f8567d6cdb328b729b318a37fa888f8834cc404c977d756f23d8a`
- gameplay-0010.ppm: `95ffe5c88279f4c1d0701bd40e7cd4a508497fcd0c2e65da0b6682e50d8a57c7`
