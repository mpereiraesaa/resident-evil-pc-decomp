# ROOM5031 published variant lighting review

The previously installed ROOM5030/5031 rig has 38 source-bound lights: six
twin-tube fittings sampled six times each and two samples at the blue sign.
Its profile existed only on the older private `room3d/43-eagle-materials`
branch. The promoted profile in `room3d/lighting/ROOM5030.toml` reproduces
the installed `.lights` SHA
`9cf9c0c65d1638fb0e65553d5836d9f01f681abd81a55f097848eee77ac202b9`
for both aliases. All 38 rays hit their intended fixture/material faces on the
current installed OBJ SHA
`5a2af94b42c449c00bf0bb977ed170b170dbcea90b19c77c879a349924f7c5f0`.
Both installed aliases hit the existing 32-bit cache
`room-v1-96c8e00a-7d2818e0.bin` on 9,952 triangles (72.74 and 69.96 ms).

The prior installation receipt
`room3d/qa/ROOM5030_LIGHTING_INSTALL_20261024.json` covers Chris/Jill
ROOM5030 cameras and bounded free views, but explicitly left the ROOM5031
variant without a native game view. On the current Windows cross-build exe SHA
`8d59f2ae26198bdbbfd92b3f3330e6b3fe99a8592625531931a140b763dc7097`,
Jill ROOM5031 passed original fixed cameras 0–5, 30/30 runner steps, six
cameras seen and exact installed mesh loaded. Full-size frames were inspected:
the stair and landing fittings remain visible, the blue sign is luminous and
the corridor remains dim. No new lighting leak or black corner was seen in
those views. This is a fixed-camera variant check; movement/story-route and
aiming gates remain open.

In the final four settled 121-frame windows, presented-frame maxima were
18.58, 18.79, 18.51 and 18.22 ms, all 0/121 over 25 ms. Sampled GPU max in
the last twelve samples was 4.708 ms. Stable-room whole-tick max in the last
six reports was 34.319 ms with 30 Hz governor pacing. The preceding QA camera
transition windows reached 25.59/33.12 ms; these are not part of the settled
claim.
