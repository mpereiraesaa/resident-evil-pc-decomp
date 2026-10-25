# ROOM40E0/40E1 added fixture rebinding checkpoint

Private branch `room3d/40e0-lighting`; no main or play-folder lighting
installation. Claude's owner commit `7bcb0e51` added eleven half-drum
side-wall lamp glow tubes and two additional strip lenses to the four strips
already bound by the old eight-sample profile. That owner commit is installed
in the play folder but has not reached main at this checkpoint.

At that checkpoint, the private profile named all seventeen physical glow objects with 23
samples: two samples per original strip, one per each of the eleven short
tubes, and two per new strip. All four original virtual script lights remain
disabled. Export against the owner's read-only reading succeeds for ROOM40E0
with 23 physical sources. Every sample ray first hits its named `fixture_ref`
glow face exactly 18 room units away in the installed 13,602-triangle OBJ.
Exact owner, profile, export hashes and per-sample hits are recorded in
`ROOM40E0_REBIND_FIXTURES_20261025.json`.

The private 32-bit baker completed a cold bake of that exact installed OBJ
and profile in 52,351.9 ms. ROOM40E1 then reused the same cache with
`cache_hit=true` in 149.743 ms. The cache is
`build/lighting-lab-40e0-current/rebind-cache/room-v1-cdeadab0-1ee1f3a4.bin`
(9,696,896 bytes, SHA-256 `98b83b75a9015d26`). This is a pre-publication
fixture; the source and cache keys must be checked again after the owner
commit reaches main.

The first private Chris native run on the installed owner source passed its
bounded driver (46/46), six fixed cameras and four modern free views. It
loaded all 23 lights and the 32-bit shadow cache (141.3 ms cache setup).
Twelve full textures streamed in 3,613 ms; the stream's maximum game tick was
9.84 ms. The ten full-size images were reviewed for the comparison below;
the generated old-trial capture directory was then removed to conserve disk.

The added tube intensity 0.35 and strip intensity 0.50 are still unapproved.
Full-image RGB means for native versus source are 61.6/63.6/60.5 versus
78.6/81.2/75.9 at fixed cam 2, and 57.8/60.7/55.8 versus 68.6/69.2/64.1
at cam 4. Cams 0, 1, 3 and 5 are much closer. Local side-lamp pools remain
weak; raising global exposure would overlight those other cameras. The
modern free views also show the original purple water-effect overlay across
the actor's lower body; its depth/compositing needs a separate check before
calling it a rendering fault. The current profile is therefore a validated
source binding and performance checkpoint, not a visual sign-off.

A bounded side-lamp test changed the eleven tubes to intensity 1.20 and range
9000, rebaked the same 13,602-triangle OBJ (43,291.4 ms), and passed another
Chris native 46/46. Fixed cams 0–4 changed by under 0.002 mean RGB: higher
light strength cannot illuminate the walkway through the current hoods.
First-hit rays from representative lamp sources toward the room hit steel
132 units away: north object.34 into object.29, south object.52 into object.47,
west object.70 into object.65. The glow faces are occluded by their owner
fixtures. I posted the measured source/receiver coordinates to Claude's
mailbox and requested a room-facing opening. That trial remains an ignored
local fixture.

Claude's installed owner correction `6cfec7aa` extends each glow tube 80
units past both ends of its hood (OBJ SHA `a5b5021c`). The private profile now
uses two conserved samples on the exposed ends of each of the eleven tubes:
34 samples across the same seventeen physical glow fixtures. All 22 new rays
first hit their named `glow.lamp` face at exactly 18 units and have at least
3,938 units of clear room-facing space; the full per-ray proof and hashes are
in `ROOM40E0_OPEN_END_SOURCES_20261025.json`. Tube energy is a new trial at
0.60 per exposed end, range 9,000. This corrects self-occlusion while
retaining the real fixture positions. The 32-bit bake completed in 18,993.5
ms against owner OBJ `a5b5021c` and produced private cache
`room-v1-a48329b4-d0d8ad8e.bin`.

The revised private Chris native run passed 46/46 scripted steps: six fixed
cameras and four modern free captures. It loaded all 34 source samples and
hit the cache in 169.4 ms. Twelve full textures streamed without failure in
2,976.1 ms, with maximum reported game tick 12.98 ms. The added exposed-end
light raised mean RGB by 16–19% in camera 2, 12–14% in camera 3, and 16–18%
in camera 4 versus the 23-sample occluded trial. Cameras 0/1 changed under
0.3%; camera 5 rose about 5–6%. Against the six original 320×240 camera
images, revised native mean RGB is within roughly 0.89–1.14× by channel.
The exposed lamp ends and wall pools are visible in full-size captures.

Jill's paired native run also passed 46/46 with six fixed cameras and four
free captures. Its fixed-camera mean RGB ratios to the original art are the
same to two decimals as Chris's; the cached lighting rig prepared in 83.4 ms.
Twelve full textures streamed without failure in 1,813.1 ms with maximum
reported tick 6.37 ms. These are bounded smoke/performance checks and do not
assert items, saves or story state.

The oversized-looking lamp disks in close shots, wet-floor/actor compositing
and exact source-detail fit remain visual holds. Settled frame timing and
installation remain open.

Owner publication is now on main `bf11565f`. Both installed ROOM40E0/40E1
OBJs and the private native fixtures are byte-identical SHA-256
`a5b5021c92de0007...`. After merging current main into this branch, profile
export from the published reading gives 34 sources and reproduces the exact
tested `.lights` bytes for both aliases (SHA-256 `23761f6c6892208b...`);
the `.lighting.json` sidecars also match exactly (`1c3ef6dc1cefe75f...`).
The platform boundary and 20 focused mansion/modern/deployment lighting
tests pass. The full suite and Windows cross-build remain before main moves.

## Revised owner mesh and soft local pools

The owner's newer 61,692-triangle ROOM40E0/40E1 mesh is installed at OBJ SHA
`5564ec0af73c8ada093e1fed289d8e34204191773b6d77a9de67e14317976d18`.
The rebinding profile has 30 explicit samples on ten strip ends and twenty
exposed tube ends. `ROOM40E0_REBIND_20261025.py` verifies all 30 against that
exact mesh: each ray first hits its named glow face, and every tube sample has
over 3,000 units of clear room-facing path.

The first native close views of the shadowed 30-sample rig had hard triangular
self-shadow wedges around the fixtures. A private trial disables the *static*
shadow mask on those 30 local emitters, retaining their authored positions,
colours and ranges. Its exported ROOM40E0 and ROOM40E1 `.lights` files are
byte-identical, SHA-256 `1bcc593a6eb43b6fc08768dde77ec6e53feb9f66acab9357e10a9474d57dc27f`.
The 32-bit baker produced a cache for this exact rig; both native room walks
loaded 30 lights with `cached=1` and no background-bake stall. The six-area
free-camera review found smooth wall pools and no obvious through-wall light
spill. The very bright lower tank patches also exist in the source art;
the room's purple floor material and wet-floor compositing remain separate
owner/rendering reviews, not claims solved by this light profile.

An initial 124-waypoint QA attempt accidentally staged the older 34-light
profile from the shared built directory. That run was discarded. The corrected
isolated build staged SHA `1bcc593a` in both the built and mod roots. Chris
and Jill each reached all 124 fixed and 124 modern waypoints, with zero
blocked points, divergences, findings, void frames or mesh errors. Both runs
loaded the 61,692-triangle alias mesh and the 30-light cached rig. The native
six-camera transport check completed 20/20 scripted steps; its last settled
121-frame window had p50 16.48 ms, p95 19.35 ms, max 21.27 ms and 0 frames
over 25 ms. These QA fixtures do not assert item, save or story progression.

Publication of this lighting revision and a complete Stage 4 story route
remain separate gates. The native camera fixture held one player position
while switching cameras, so the walk's whole-room views, not that fixture,
were used for visual review.
