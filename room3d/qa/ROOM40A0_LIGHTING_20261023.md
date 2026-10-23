# ROOM40A0/40A1 Room 003 lighting component

All seven HD references reviewed. The desk's opal lamp is visible in cameras1/2;
there is no visible ceiling source. Cameras4/6 are bookcase/drawer close-ups;
room views use cameras0/1/2/3/5 plus free poses. The source is the modeled
object.4 table lamp: four conserved sphere samples, total intensity1.8,
color[1,.90,.70], range10500, radius80, no flicker. The old floating room-center
helper is disabled. Ambient[.065,.052,.035], exposure1.45, no scattering.

This is a source-profile component, not full-room or final shadow-quality
acceptance. Hard desk/chair shadow boundaries remain visible. The corridor is dim but
readable; lamp pool and upper wall falloff are present. Repeated streaked
timber, conical open-top shade instead of the art dome, square pen pot
without pens and flat bookcase relief remain owner fidelity limits. The
fixture retains the existing east-door cabinet entity; no puzzle-state edit
or cabinet-clearance acceptance is claimed. Free views expose lamp, upper
walls/bookcase and corridor; actor occlusion limits the bed framing. No
normal walk, book/drawer puzzle, item, door or story sign-off. These limits
have been reported to the owner.

215 relevant checks, platform boundary and diff checks passed; root Windows
cross build passed. Exact-runtime lighting cache55ff6cee-97477033: cold offline
3116.96ms, matching actor-variant warm73.3869ms. Offline timing is not a
runtime entry pause.19552triangles/variant. Owner geometry/material files
are frozen for review and are not changed by this lighting profile.

Both actors42/42 posed observation commands, five fixed room views and four
free poses each; all18 images inspected full-size. NVIDIA1280x960, SMAA and
interpolation enabled, QA_TURBO0. Reviewed mesh SHA256
`3552b5e87438bd1b33722d77e7ce50294a5108d916a3cd30a9bd577007aac8f5`; PE SHA256
`c5cb20039ce7da3ac168f372d0e4a5144d037dc2f7da3a2d6eff7b954cc4837b`.

| Measurement (ms) | Chris | Jill |
|---|---:|---:|
|Whole-session maximum|3907.370|3910.440|
|Emitted frame maximum after lighting-ready|451.660|472.610|
|GPU weighted mean after lighting-ready|2.960|2.985|
|GPU sample maximum after lighting-ready|21.538|18.225|
|Post-capture idle maximum excluding first window|21.270|20.650|

Lighting-ready measurements include texture streaming, captures and view
switches; first rolling window can straddle earlier work. Idle interval is
twelve seconds between commands41/42 after three seconds of settling;
first window excluded. These are idle observations, not steady walking or
a matched speedup claim. Startup, texture readiness and pacing remain open.

chris: idle maxima[32.93, 21.27, 18.63, 19.39, 20.39, 19.57]; GPU samples7260; mesh preparation['310.0']ms.
[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=55.9 ms render_calls=3
[room3d] texture stream ready: 19 full textures, failures=0 render_calls=365 elapsed=6431.6 max_tick=6.28 allocate=0.01 rows=3.51 publish=0.01 ms

jill: idle maxima[33.06, 20.65, 18.15, 19.75, 19.49, 19.24]; GPU samples7020; mesh preparation['319.9']ms.
[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=63.9 ms render_calls=3
[room3d] texture stream ready: 19 full textures, failures=0 render_calls=119 elapsed=2368.7 max_tick=7.31 allocate=0.01 rows=4.04 publish=0.01 ms

Cache 2511392bytes, SHA256 `022d4af0345ba59a0fa6065e4d83e8f2fc816f8a6e4ff62e7195d7bbcaea384c`. All27 frozen owner inputs are guarded at installation.

## Installed receipt

Exactly five lighting files installed against main9981910; all27 owner
inputs remain hash-identical. Final warm verification46.4465ms. Atomic
replacement with in-memory rollback, no retained backup.

- `mods/Stage4/room40a0.lights`: `74f9566126fb104cb2a7e03a42ee381e103bd9111e0ed3e7aa680c3e4b5e88d5`
- `mods/Stage4/room40a1.lights`: `74f9566126fb104cb2a7e03a42ee381e103bd9111e0ed3e7aa680c3e4b5e88d5`
- `mods/Stage4/room40a0.lighting.json`: `efd8c2318f2b0278d3fcc3392783a3ba218800fd22e0f118ede449589485e432`
- `mods/Stage4/room40a1.lighting.json`: `efd8c2318f2b0278d3fcc3392783a3ba218800fd22e0f118ede449589485e432`
- `lighting-cache/room-v1-55ff6cee-97477033.bin`: `022d4af0345ba59a0fa6065e4d83e8f2fc816f8a6e4ff62e7195d7bbcaea384c`

Completed captures/logs/session copies and bake staging pruned after review;
installed assets/cache and reusable local QA tools retained.
