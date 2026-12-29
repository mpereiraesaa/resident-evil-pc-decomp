# ROOM50E0/50E1 save-room lighting native review

The initial owner OBJ aliases SHA-256
`91b553bda18e8f63cf7181a6129b1b024f9d4266c3ea586c747a04e934b39114`
and camera aliases
`e21f91fd2fc9bfef69e080864dd63e1ed9476b10bab35b8f5584c1291c88196c`
were held fixed for the first balance trial. The source proof ray-binds three samples to each wall tube
(`object.32` and `object.33`) and one to the desk lamp's glowing underside
(`object.5`), exactly two units from their faces. The original three virtual
lights are disabled. Both aliases export the same seven-light rig; a 32-bit
offline bake of 4,276 triangles hit the same cache for both aliases.

Reference: decoded original RC50E0 and RC50E1 PAKs, both RDT cameras. Three
profile passes raised the cool fill to the original's bright save-room level;
the first candidate was about 35–40% too dark. Final Jill fixed-view whole
RGB means at 320x240 are source `[64.1, 63.5, 58.2]`, native
`[59.9, 58.7, 51.9]` for camera 0, and source `[81.0, 79.7, 71.5]`, native
`[74.0, 71.9, 64.0]` for camera 1. The actor and changed geometry affect
whole-frame means, so these are balance guides, not pixel equality claims.

The Win32 play-folder executable used for the initial reviewed runs had SHA-256
`91ed6783a16ef5395aa742cf0f6cb16e520869c65f0ef5d644ea200e5aa85005`
loaded both aliases. Final Jill fixed cams 0–1 plus three free views passed
26/26 steps; final Chris fixed cams 0–1 passed 14/14. Full-size captures of
the original cameras and free angles were inspected. No light leak or black
lighting corner appeared in those sampled views. A full lit story-route
replay remains open.

Jill's final settled window: presented-frame max 20.37 ms, 0/121 over 25 ms;
sampled GPU max 3.75 ms; whole tick max 34.73 ms with 30 Hz pacing. Chris's
first final window had 60/119 presented frames over 25 ms while another
agent's software-room suite was active. A repeat on the post-merge Windows
cross build SHA-256 `42aa7b2a0fb64b651a5d7b0778b2f9555f140ab0f3a2c21badf8d9d725c83cbb`
passed fixed cameras 0–1 (12/12 steps) while a separate room rebuild was
also active: last settled presented max 24.32 ms, 0/121 over 25 ms, sampled
GPU max 3.261 ms and whole tick max 37.42 ms under 30 Hz pacing. The earlier
over-25 result did not recur in this comparable, CPU-contended run. Entry and
capture spikes are not included in the settled figure.

The owner then changed the RC50E1 shelf back to near-black and replaced the
cross beam's procedural wood grain with concrete. The final owner OBJ aliases
are SHA-256 `545eff583ab871d03b01b3b03b100efc5cceb7f1a313ddad9df71275c8145a20`,
cameras `1711531b23e24e5724e6854ff3dc3d7ca1909e32da16e662df5f1f5ac3286863`.
All seven source samples still hit the same `object.32`, `object.33` and
`object.5` glow faces at 2-unit offsets; `.lights` bytes are unchanged.
The revised 4,188-triangle mesh has a new 32-bit cache
`room-v1-7c01eb49-ab7179f4.bin` (SHA-256
`a17ddc96732c400c90786cd6caa11b7ce7c4ec29cf2172433245eba3b0b2a893`),
shared by both aliases.

Final native review on that corrected mesh used the post-merge Windows cross
executable SHA-256
`42aa7b2a0fb64b651a5d7b0778b2f9555f140ab0f3a2c21badf8d9d725c83cbb`.
Chris and Jill each passed both original cameras plus three free views,
26/26 steps. Full-size source/native views were compared: the shelf now reads
as a recessed dark interior under a pale frame, the beams read as concrete,
and no sampled angle shows a lighting leak or black corner. Last settled
presented-frame maxima were Chris 20.32 ms and Jill 19.42 ms, both 0/121
over 25 ms; sampled GPU maxima 3.739 and 3.533 ms. Whole-tick maxima were
33.78 and 34.49 ms with 30 Hz pacing. The full lit story route is still open.
