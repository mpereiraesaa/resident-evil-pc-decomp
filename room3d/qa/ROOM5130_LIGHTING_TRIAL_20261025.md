# ROOM5130/5131 main-lab lighting trial

Private branch `room3d/5130-lighting`; no main fast-forward or play-folder
installation. Owner OBJ aliases `242cf951` and cameras `2b79b113` match the
source proof. Six `glow.tank` cores and the `glow.capsule` core are real mesh
faces. The profile disables the six virtual `[[light]]` entries and exports
15 samples bound to those seven objects: two just outside each clear tank
wall, three on the capsule's open north face. Rays from each core center hit
the asserted luminous object/material; the exact surfaces and offsets are in
`ROOM5130_SOURCE_LIGHTING_20261025.json`.

The 32-bit baker built `room-v1-7da231f5-aeff56db.bin` for 15,632 triangles;
the next call returned `cache_hit=true` in 61.95 ms. The three focused
lighting modules passed 14 tests. A private Chris native run used the explicit
Windows cross build `a1a0fa90`, loaded the matching OBJ, visited all eight
original cameras, and completed 38/38 steps. Full-size captures were reviewed
against RC5130–7. The green tanks and white capsule light their nearby floor,
but the room walls, ceiling and distant cabinets remain appreciably darker
than the source. There is no obvious source leak or black corner in those
eight camera views. The last settled profile windows had presented maxima
18.50–20.63 ms, 0/121 over25 each; sampled GPU max 3.866 ms and whole tick
max 34.256 ms with 30 Hz game pacing. Earlier camera-switch/QA windows spiked
and are not used as a quiet performance claim.

**Held:** RC5132/3 visibly show pale ceiling strip diffusers supplying cool
fill, but the installed OBJ has no luminous ceiling face; only the six green
cores and capsule use glow materials. Claude was asked to add those owner
fixture faces. The current cool ambient is provisional and the profile needs
a source rebind and all-camera Chris/Jill native review after that update.
This trial is not a final room lighting acceptance or installation. The full
lit Stage 5 story route also remains open.
