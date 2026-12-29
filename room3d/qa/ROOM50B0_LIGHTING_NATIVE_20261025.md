# ROOM50B0/50B1 cell-entry lighting review

The installed OBJ SHA
`919a8821079e3f373e0af8252de56417ec7d52ab188c6f5a54eb5ef868e4776c`
has five ceiling glow discs, five low wall lamps and an amber beacon lens.
All eleven light samples ray-hit those exact luminous faces at two room units.
The room script's three virtual lights are disabled. Both aliases export
identical `.lights` SHA
`1ff75c46b527f9dca26a47dd7a3a8368023fa52d23d41e55f6fa166c478901a2`.
The 3,722-triangle 32-bit cache is `room-v1-b68f2886-266929c4.bin`, SHA
`e6584f887039ce252494d2b410da87bb9a563c8ed99918c6f8a7488b35db5c07`;
the second alias hit it in 58.0 ms.

The first rig underlit the corridor floor and walls. The final profile raises
ceiling intensity and ambient modestly while preserving the source art's dark
blue-green cell-entry mood. Full-size native views and RC50B0–3 were compared.
The original art has a brighter, more reflective floor than the current
`concrete.floor` material with gain 0.45; changing only the lamps to match that
floor would also overlight the walls. This remains an owner material review.
The final fixed and valid free views show no black corner or lighting leak.

With current-main Windows cross executable SHA
`4a30ebb88e46fb90f0727c323b9c688a65e4b525efc6782679aeecfdc0956104`,
Chris ROOM50B0 and Jill ROOM50B1 each passed fixed cameras 0–3 and a
room-specific modern free view, 26/26 runner steps and four fixed cameras
seen. The free view looks down the cell corridor from `(4000, 5000)`.

In the final four settled windows, Chris presented max 21.92 ms and Jill
19.38 ms, with 0/121 frames over 25 ms in each. Sampled GPU maxima were
3.386 and 3.283 ms. Stable-room whole-tick maxima were 36.950 and 34.550 ms,
including 30 Hz governor pacing. Camera-switch QA windows are excluded from
these settled maxima. Focused lighting tests: 19 passed. Platform boundary:
passed. Windows cross build on current main: passed. This is a bounded
lighting check, not the full Stage 5 story route.
