# ROOM50E0/50E1 save-room lighting native review

The installed owner OBJ aliases SHA-256
`91b553bda18e8f63cf7181a6129b1b024f9d4266c3ea586c747a04e934b39114`
and camera aliases
`e21f91fd2fc9bfef69e080864dd63e1ed9476b10bab35b8f5584c1291c88196c`
were held fixed. The source proof ray-binds three samples to each wall tube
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
last window had 60/119 presented frames over 25 ms while another agent's
software-room suite was active. **A quiet Chris repeat is required before
publication.** Entry/capture spikes are not included in the settled figure.

Owner geometry/material follow-up sent by mailbox: RC50E1's open right shelf
reads as a broad solid pale front in the native model, and the broad cross
beam has a bright wavy texture unlike the original concrete. The lighting
profile does not alter either owner surface.
