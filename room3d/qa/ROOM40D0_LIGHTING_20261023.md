# Water tank entry lighting draft — 2026-10-23

Private ROOM40D0/40D1 draft, not installed or visually accepted. Reviewed
HD0–4,6–7 and original camera5 (no HD5). Four modeled strip rectangles
(objects4–7) emit from three equal longitudinal midpoints each, twelve units
below their luminous underside: y=-4128, x offsets±length/3 and0. Three
samples conserve total2.4 per fixture; warm-neutral[1,.96,.84],reach10000,
radius60,no flicker. Ambient[.065,.065,.055],exposure1.45,no scattering.
The four old floating helpers are disabled. Explicit source refs bind each
sample to its modeled object; collector does not yet expose strip geometry.
Manual samples match the current Builder strip box implementation.

Geometry/source limits reported to the owner: HD3 shows three north-passage
fittings. Approximate original pixelcentres(105,28),(100,58),(105,70), using
RDTcam3 origin[30744,-2160,19746],target[22284,-1800,22032],focal257 and the
modeled undersidey=-4140, intersect at[24274,-4140,20108],
[20497,-4140,20121],[17469,-4140,20471]. The sole modeled north strip at
[12000,-4140,20500] projects(101.2,81.5); it does not match those positions.
No geometry moved or missing fixture invented by this draft. The cropped
exit sign is unmodeled and its unseen centre is not inferred. Vents and
fixture housings remain missing per owner ledger. Therefore source/geometry
alignment and final DoD10 are unresolved even if the current draft lights
its existing modeled fixtures.

215 relevant Python checks, profile export/count/conserved-energy checks,
platform boundary and diff checks pass. Four reading references disabled,
12 explicit samples exported. Exact-runtime cache28709664-876a456b,
8144triangles,cold offline6102.02ms. No native image/frame-time/gameplay,
crate-push, stair/ladder, door or story acceptance yet. Active bake staging
retained for the future review; no duplicate texture export generated.

## Native v1 rejected; v2 revision

Both actors completed 62/62 observation commands. All fourteen Chris
captures were inspected; Jill images were not counted as visually reviewed
because the draft was rejected for excessive broad fill. The fixed views
lose the reference contrast between fittings. Door/stair free poses also
put the actor too close to the camera; shorten their booms for v2.
The material has large repeated dark round spots rather than the art's
finer vertical roughness; reported to the owner, no owner files edited.
V1 was not installed.

chris: whole max 3918.5 ms; post-lighting-ready emitted max 663.03 ms; idle max excluding first rolling window 21.02 ms. Whole/post-ready include startup, streaming, captures and switches; no walking guarantee.
jill: whole max 3918.07 ms; post-lighting-ready emitted max 573.91 ms; idle max excluding first rolling window 20.61 ms. Whole/post-ready include startup, streaming, captures and switches; no walking guarantee.

V2 ambient [.030,.030,.026], exposure 1.40; each strip retains three
equal samples, now .55 each (1.65 per fitting), range 8000. Physical
sample positions unchanged. Native visual acceptance pending. Completed
v1 captures, logs and copied fixtures removed; reusable tools retained.

V2 bake: `room-v1-1037e840-c6345b30.bin`, 8144 triangles, 7684.81 ms
cold offline; SHA256 `65e35c74f66c6669c18c3a922ad6d12df991beab96c282331f04b5f0d8ee035d`.
Ten focused checks, platform boundary and diff checks passed after retuning.

## V2 native source-profile review

Both actors passed 62/62 observations (Chris 211.33 s, Jill 211.32 s).
All 28 captures were inspected: eight fixed views and six attempted free
poses per actor. The reduced fill retains darker inter-fixture gaps and
readable floor, closer to the reference. Approved as an installed source-
profile component, not DoD 10 or full-room acceptance. Missing/misaligned
north fixtures and exit sign remain; concrete has overlarge repeated pits,
reported to the owner. Plain glow boxes lack tube/housing detail. Door and
stair close-ups are partly obscured by the actor, so do not establish
complete asset or camera-safety coverage. No crate push, ladder, stairs,
ordinary walk, door transition, story or puzzle acceptance.

Runtime SHA256:
`0c687e8420544ede21b2305eeeea221241c6c45d1063828de57aa0a5866b631d`.
Mesh SHA256 both actors:
`08f08536e4ad40ffe402deef5382205d3e47cab1f5371bd57bdfc5cb5815299c`.
NVIDIA 1280x960, SMAA/interpolation, canonical cache, no turbo.

chris: whole-run max 3919.12 ms; maximum emitted after lighting-ready 98.78 ms; idle max excluding first overlapping window 18.3 ms. GPU mean/max 3.101/12.889 ms (10320 samples). Mesh/material preparation 284.7 ms.
`[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=64.7 ms render_calls=3`
`[room3d] texture stream ready: 7 full textures, failures=0 render_calls=49 elapsed=1194.3 max_tick=4.58 allocate=0.01 rows=2.74 publish=0.01 ms`

jill: whole-run max 3918.69 ms; maximum emitted after lighting-ready 554.91 ms; idle max excluding first overlapping window 22.15 ms. GPU mean/max 3.116/13.457 ms (10320 samples). Mesh/material preparation 316.1 ms.
`[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=61.6 ms render_calls=3`
`[room3d] texture stream ready: 7 full textures, failures=0 render_calls=49 elapsed=1223.2 max_tick=6.27 allocate=0.01 rows=3.73 publish=0.01 ms`

Whole/post-ready windows include boot, streaming, switches and captures.
Idle is a twelve-second observation, not a walking guarantee or speedup
claim. Seven full textures and zero failures per actor. Owner inputs
remain frozen; no geometry/material or executable installation planned.

After merging main 6f53132 and selecting only the reviewed basement
profile/QA commits, 215 relevant checks passed in 69.881 s; Windows
cross-build, platform boundary and diff checks passed. No src or build-list
change from the current installed packed-mip runtime.

## Installation and cleanup

Verified five-file lighting-only install from main def11ef5630814bc14d81e62cb706d2881d2064b.
Sixteen owner inputs unchanged. Variant exact-cache check: 60.918 ms.
Installed SHA256:

- `mods/Stage4/room40d0.lights`: `311cde6f875f5c9fcc344c6dc9c37bd04561b0f62029ab0556ad16d99edb74bb`
- `mods/Stage4/room40d1.lights`: `311cde6f875f5c9fcc344c6dc9c37bd04561b0f62029ab0556ad16d99edb74bb`
- `mods/Stage4/room40d0.lighting.json`: `9aa3345497ed5fc94aee1bcf2c2cdc97662b351ead8c32046f362b4cc28b4a9d`
- `mods/Stage4/room40d1.lighting.json`: `9aa3345497ed5fc94aee1bcf2c2cdc97662b351ead8c32046f362b4cc28b4a9d`
- `lighting-cache/room-v1-1037e840-c6345b30.bin`: `65e35c74f66c6669c18c3a922ad6d12df991beab96c282331f04b5f0d8ee035d`

Rollback preimages existed only in memory; no retained backup. Completed
review staging, captures, logs and copied fixtures removed (285068018 bytes).
Canonical assets, installed cache and reusable QA tools retained.
