# ROOM3020/3021 Falls lighting native review — 2026-10-25

The profile in `room3d/lighting/ROOM3020.toml` exports the same 16-source rig
for both character aliases. Nine window samples ray-hit `window.0`/`grating`
at an 8-unit offset on the installed 8,874-triangle OBJ. The two virtual RDT
lights are disabled. Three cool bounce sources carry the high-window wash and
four small warm helpers illuminate the call point. The source proof is
`ROOM3020_SOURCE_LIGHTING_20261025.json`.

Review used the current-main Windows cross build SHA `59b793a7`, 1280×960
native rendering, SMAA, interpolation, 32-bit baker, and the revised dark-teal
water MTL SHA `6b41a837`. Chris fixed cameras 0, 1, 2, 4, 6, 7 and a free
view passed 34/34; a second run for cameras 3 and 5 passed 14/14. Jill fixed
cameras 0–7 and four free views passed 54/54. All captured views were inspected
at full size. The culvert and ceiling stay dark, the grated opening lights the
court, the pools have narrow highlights, and the call-point patch is local.
No sampled black leak or abrupt camera lighting change was observed.

At the settled end of the full Jill run, presented max was 18.39 ms with
0/121 frames above 25 ms; GPU max was 3.610 ms, and whole tick max was
34.335 ms including 30 Hz pacing. The corresponding Chris subset maxima were
18.20 ms presented (0/121 above 25), 3.095 ms GPU, and 34.110 ms whole tick.
The 32-bit bake was cold in 8,435 ms and the alias then loaded in 57.37 ms;
both aliases use `room-v1-5cd6a19b-16985715.bin`.

Original-art comparisons put Chris camera 0 near the art's overall exposure;
camera 7 is also close. Cameras 1, 2, and 4 remain brighter than the art,
while camera 6 is somewhat darker. This is accepted for the lighting pass:
global dimming would lose the water edge and call-point visibility. The
conversion still simplifies the culvert interior, grating and static falls,
and the stone floor is more evenly lit than in the original art. Full Stage 3
story-route validation and the whole-room definition of done remain open.
