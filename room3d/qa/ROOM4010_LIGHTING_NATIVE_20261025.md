# ROOM4010/4011 lighting native review — 2026-10-25

The three-source profile uses the real shaded desk lamp, a weak corridor
spill, and a broad warm return from that lamp against the bedroom timber.
The curtained window faces black night and is disabled. The original builder
lamp point is inside its solid brass stem (first hit 40 units down); the
profile's 60-unit sideways and 160-unit upward shift clears rays toward the
rug, wall and entrance door. See `ROOM4010_SOURCE_LIGHTING_20261025.json`.

The final candidate was compared at full size with RC4010, RC4011, RC4012
and RC4014 after the owner's corrected door, rug and wardrobe pictures were
installed. Chris fixed cameras 0, 1, 2 and 4 passed 22/22. Jill passed the
same four fixed cameras and four modern free views, 38/38. The corridor stays
dim, the desk lamp reads as the bedroom source, and none of the free views
showed a black leak or abrupt pool edge. Chris whole-frame means for cameras
0/1/2/4 were RGB 29.5/21.2/14.1, 50.3/35.2/22.3, 46.9/32.4/18.3 and
24.3/15.5/8.5. The original art's corresponding means were 31.2/21.3/9.2,
36.8/22.2/9.4, 44.9/28.5/12.5 and 47.4/28.4/11.9. The art has baked warm
light and different close-up composition, so these means are context rather
than a per-pixel acceptance metric.

Final settled whole-tick maxima were 34.484 ms for Chris and 33.831 ms for
Jill, including the game's 30 Hz pacing. The final sampled GPU maxima were
2.476 and 3.294 ms. The 32-bit bake is shared by both aliases at 5,190
triangles, cache key `room-v1-aa65bf6f-b84c4dbe.bin`.

The remaining art mismatch is owner-side: the modern camera's rug reads as a
flat pale rectangle versus RC4012's darker bordered rug, and the desk/drawer
in camera 4 lacks the bright tan drawn surface and detail in RC4014. I sent
both findings to the room owner. The bedspread, curtains and nightstand are
also simplified as documented in the owner's handoff. Camera 3 is the
original close-up backdrop. Full Stage 4 story route and whole-room definition
of done remain open.
