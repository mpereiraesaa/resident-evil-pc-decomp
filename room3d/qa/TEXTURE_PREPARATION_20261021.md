# Single-build cold texture preparation — 2026-10-21

Validated cache-only change. Courtyard scene lighting remains a separate private candidate.

Cold PNG preparation built a full reference mip chain once while publishing its
lossless disk cache, then rebuilt it for the upload result. The candidate builds
one packed chain and shares those pixels with disk publication. Cache format,
public API, preview contents, authored PNG authority and upload schedule remain
unchanged. Optional cache failure still returns the complete decoded mip chain.

A 32-bit CPU-only harness compared the old and new implementations in alternating
orders, ten cold samples each for three actual 4K textures. GPU calls were absent;
these are component CPU measurements, not end-to-end room-load or steady-frame
acceptance. Median milliseconds:

| Input | Baseline | Candidate | Reduction |
|---|---:|---:|---:|
| codex-greenhouse-sculpture-stone-v1.png | 1561.74 | 1351.20 | 13.48% |
| codex-greenhouse-ivy-palmate-v3.png | 1629.49 | 1445.32 | 11.30% |
| doorart-0.png | 1321.22 | 1157.20 | 12.41% |

Every packed pixel digest matched between baseline and candidate. The full
published cache bytes also matched for all six paired publication comparisons.
Warm cache behavior was exercised; the warm reader is unchanged.

The new 32-bit regression compares every mip with the reference filter for 1x1,
67x39 and 1031x769 RGBA PNGs. It covers cold/warm preparation, preview contents,
corrupt-cache repair, byte-identical public cache publication, an unwritable
cache path and disabled caching. All cases pass. Existing cache integrity,
bounds, concurrent publication and worker cancellation/supersession/shutdown
harnesses pass too. Windows cross-build and platform boundary pass. All 865 Python checks pass across the 832 room-tool cases and 33 supplemental
cases. Production code and test files match the tested worktree; its only extra
file was the separate courtyard profile, excluded from this publication.

This does not resolve the measured 6.7–6.9 second cached stream, its 8 MiB per-call
upload ceiling, overall room-loading latency, or frame pacing. Those remain
separate performance work; no default upload-budget change is included here.

Receipts relative to worktree 43: build/mansion/game-goal-10c/texture-prepare-perf/
result.json, samples.json, regression.log, cache-test.log, stream-test.log,
windows.log, and room-suite.log. Raw benchmark cache copies may be pruned after
hash verification; source PNGs and sample/cache parity receipts remain.

The built Windows candidate also passed an empty-cache native smoke (8/8
commands, all 16 textures ready, zero failures). Four further sequential
baseline/candidate/candidate/baseline cold-cache game runs under one GPU lease
passed 8/8 each. Streaming times were 4540.8/3699.7/3172.3/3690.8 ms; the two
baseline samples averaged 4115.8 ms and candidates 3436.0 ms. This small sample
supports the CPU improvement without establishing an overall room-load or
steady-pacing guarantee. Max preparation ticks were 6.22/4.74/4.54/4.30 ms.
All five full-size smoke/ABBA PNGs were individually reviewed; an unchanged
500x250 wall region was pixel-identical in every comparison. The known courtyard
coplanar-wall defect is independent and remains pending with its geometry owner.

Additional receipts: supplemental.log, native-cold-smoke.log,
native-abba-results.json, native-abba-summary.json, and the corresponding
room300-lighting-open-v1 native PNGs/manifests.
