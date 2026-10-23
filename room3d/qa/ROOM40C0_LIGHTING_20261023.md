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

## V2 source-profile review completed

All 24 v2 captures were visually inspected: eight fixed 3D views and four
free poses per actor. Both actors passed 54/54 observation commands
(Chris 194.81 s, Jill 193.27 s). The focused north-wall/fireplace pool is
closer to the reference mood than v1, retaining readable floor and panels.
Approved for source-profile installation only. Coarse stair-stepped fireplace
and root shadows remain; roots still look metallic, panels have printed
relief, the fireplace differs from the art, plants and corridor lamp geometry
are missing. This is not DoD 10 or full room acceptance. No boss fight,
puzzle, story, ordinary walking, door or camera-safety acceptance was tested.

Native runtime SHA256:
`2debec6e6801bf404ca27047c3dd542fdce37437a210e2c1d639aede83ec4fb1`.
Both mesh hashes: `cbc34b57ae59fff3224573b1afb8a45c083a0b12f07327ba3e4ce56e960d516d`.
Current main Windows cross-build passed after merging main 8194ef1; source
matches the already installed runtime (no src/build-list changes).

1280x960 NVIDIA, canonical texture cache, SMAA/interpolation, no turbo.
Chris/Jill whole-run maximum ticks: 3918.72 / 3919.14 ms, including startup.
Maximum emitted after lighting-ready: 97.70 / 371.70 ms, including texture
streaming, captures and switches; not steady gameplay measurements.
Twelve-second idle maxima after excluding the first overlapping rolling
window: 20.53 / 20.76 ms. GPU weighted mean 2.851 / 2.834 ms, maxima
12.401 / 8.900 ms (9240 samples each after lighting-ready).
Mesh/material preparation: 409.6 / 304.0 ms. Lighting warm-ready:
51.1 / 55.4 ms. Texture-ready: 2908.6 / 2811.3 ms, 17 full textures,
zero failures; max upload tick 6.96 / 7.29 ms. No speedup claim or
frame-rate guarantee follows from these idle observations.

## Installation and cleanup

Verified lighting-only installation from main e279bb7be9542dbdcc76a65b4febdd918d743a84.
All 25 owner geometry/material inputs remained unchanged. Variant bake
reused the exact cache in 57.94 ms. Installed file SHA256:

- `mods/Stage4/room40c0.lights`: `0e6af2f9b8e800e875e8e46d0f7e47b3b7d3bf9444196e5de49d15be0997a22c`
- `mods/Stage4/room40c1.lights`: `0e6af2f9b8e800e875e8e46d0f7e47b3b7d3bf9444196e5de49d15be0997a22c`
- `mods/Stage4/room40c0.lighting.json`: `73b8d0c7406b85f0a26c73138850f35633662c3c54cf6843228b4a10a15f217e`
- `mods/Stage4/room40c1.lighting.json`: `73b8d0c7406b85f0a26c73138850f35633662c3c54cf6843228b4a10a15f217e`
- `lighting-cache/room-v1-da452e86-53b1218f.bin`: `9269a5d61827b5fa8e8445da4576c9209398c7aede4b5599dd62781d203b8f0e`

Only these five lighting files were installed; rollback preimages existed
in memory only. Completed staging, captures, logs and copied review inputs
were removed (822437556 bytes). Canonical assets, installed cache and
reusable QA tools remain. No retained backup.
