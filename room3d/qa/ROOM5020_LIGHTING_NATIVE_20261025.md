# ROOM5020/5021 ladder-room lighting review

The profile binds six samples to the two real wall-tube glow meshes and two
samples to the red lens over the door. All eight samples ray-hit their intended
owner/material faces exactly two units behind their positions on the installed
ROOM5020 OBJ SHA `e784c7f673b6f1d5ba0ef1c7f6c63a6def4a54baa788a85c7759eef66c5cc8dd`.
The virtual room-script lights are disabled. Both aliases export identical
`.lights` bytes SHA `4e11b43423488cba8f6dca978efdbc237f3c1862dbd22de400cf70e6733f29a9`.
The 32-bit baker made `room-v1-37104bdc-2f428706.bin` for 3,602 triangles;
the alias read hit the same cache in 55.9 ms.

The first private rig underlit the door and ladder views. The second increased
the tube samples from 0.35 to 0.55 intensity, extended their range from 6,800
to 8,000 and raised ambient/exposure modestly. Full-size source RC5020–3 and
native frames were reviewed. The v2 native frame means for cameras 0–3 were
RGB `[46.3,45.9,42.9]`, `[48.6,48.3,45.4]`, `[39.1,39.2,36.7]`, and
`[38.5,38.8,36.4]`; source art means are `[52.7,50.5,41.8]`,
`[53.5,51.5,43.0]`, `[39.7,37.4,28.9]`, and `[32.4,31.1,23.3]`.
The different geometry, actor, and baked art prevent pixel equality; the
candidate preserves the dim laboratory mood while improving the first two
views. The painted art's warm bias and the room's single-bar tube geometry
remain material/owner differences.

With cross-build executable SHA
`8d59f2ae26198bdbbfd92b3f3330e6b3fe99a8592625531931a140b763dc7097`,
Chris ROOM5020 and Jill ROOM5021 each passed original fixed cameras 0–3,
22/22 runner steps and four cameras seen. Three Chris modern free-camera source
views passed 18/18 and showed both wall tubes and the red lens in their
surrounding geometry; no obvious light leak or black corner appeared in the
reviewed images. This is a bounded lighting check, not a whole-room story walk.

In the final settled windows, fixed Chris presented max 18.52 ms and Jill max
21.62 ms, each 0/121 frames over 25 ms. Chris free-source final windows max
24.85 ms, 0/121 over 25 ms. Sampled GPU maxima in the last ten samples were
3.386, 3.528, and 4.016 ms. Final stable-room whole-tick maxima were 34.378,
36.438, and 35.957 ms respectively, including 30 Hz governor pacing. Camera
switch/QA windows can exceed 25 ms and are excluded from these settled maxima.

The lighting is suitable for installation after the test/build gate. Full
Stage 5 story-route and owner DoD checks remain separate.
