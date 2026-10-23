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
