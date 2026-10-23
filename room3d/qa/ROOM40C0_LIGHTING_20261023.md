# Plant42 source-profile draft — 2026-10-23

Private ROOM40C0/40C1 draft; not installed or accepted. All8HD reference views
reviewed. Hall0–6 has warm diffuse wall pools without a visible fitting or
lit fire. Keep two existing hall spill helpers, calibrate warm[1,.94,.84],
upper intensity.65/range15000,lower1.5/range13500. Ambient[.05,.045,.035],
exposure1.5,no scattering. This does not invent a hall lamp or burning fire.

Camera7 has one warm wall lamp. Its centre at HD pixel(720,256), original
pixel(180,64), RDT camera7: origin[21996,-3492,9936],target[29484,-720,18036],
focal230. Ray intersection with the reading's east wall x30100 yields
[30100,-3411.429,17340.860]. The z16550 alternative lies in the open zone
join x25100–30100. Pull220 inward to[29880,-3411.429,17340.860], correcting
existing helper light.2 with offset[380,88.571,-1659.140]. Warm[1,.89,.65],
intensity1.6/range6500/radius70,no flicker. The fitting itself remains missing
in owner geometry. Disable the other unsupported passage helper light.3.
Four reading references resolve to three exported lights.

215 relevant Python checks, boundary and diff checks passed. Profile
resolution/export succeeds; exact-runtime cache90fdc03b-b96148ef baked for
12950triangles in1858.99ms cold offline. Native review started with current
main's packed-mip runtime, canonical installed texture cache reused, both
actors queued sequentially under one GPU lease. Neither actor's observation
completion nor visual/DoD10/full-room/puzzle/story/camera-safety acceptance
is claimed by this draft receipt. Installed owner inputs are frozen for
review; no geometry/material changes. Native results follow after inspection.

Cache SHA256 `68d6ebc9a372cd0270c03a5676e170c5763516dc3583ba7c85214057f34e16a6`.

## First native draft rejected

Both actors completed54/54 observation commands on v1, but visual inspection
of all12Chris images and the first3Jill fixed views showed broad, even wall
fill that loses the reference's localized warmth/dark edges. Remaining9Jill
captures were not treated as visual acceptance and were discarded with the
rejected draft. Metal-like root highlights and coarse root shadow edges are
also visible; iron.root receives roughness.3/metallic.8 from the current
Room3D material-name classifier. Reported to the room owner; geometry and
material inputs left untouched. No installation from this draft.

V2 reduces ambient to[.03,.028,.022], exposure1.45; upper diffuse helper
intensity.35/range14000. Lower helper shifts[0,500,7000] to[10500,-3000,16000],
intensity2/range10000, concentrating the warm wall/fireplace pool. This is
an authored diffuse approximation, not a newly invented fitting or fire.
Corridor source is unchanged. Native review pending for the new exact rig.

V2 exact-runtime bake: cacheda452e86-53b1218f,12950triangles,2186.37ms
cold offline; SHA256 `9269a5d61827b5fa8e8445da4576c9209398c7aede4b5599dd62781d203b8f0e`.
Ten focused lighting checks passed after retuning. New native runner queued;
only its completion and inspection can establish the new review result.
