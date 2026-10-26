# ROOM1180/6180 storeroom material candidate

Historical trial record. The later reviewed result is documented in
`room3d/qa/ROOM1180_DONE_20261026.md`.

Private branch `room3d/codex-1180-material`; no main or play-folder installation.

The two original 320×240 views in `assets/USA/Stage1/RC1180.pak` and
`RC1181.pak` show tan plaster, brown floorboards and ceiling timber, a panelled
wood door, a wood item box with pale metal framing and an iron U pull, and a
yellow barrel. The reading now uses 4K
library materials for repeated floor, ceiling, wall, crate, chest, drum and
iron surfaces. The door keeps its original-art leaf, which the exporter reports
as 100% art coverage. A stale camera-1 plaster crop was removed so the modern
view does not stretch that low-resolution image across the walls.

The first 1180 build was 4,192 triangles. Its no-render gate found open hoop
edges on the drum and three faceted small cylinders. The drum now has a
32-segment body with three closed metal hoops; the other cylinders have 24
segments. The final 1180 and 6180 builds are each 4,744 triangles. Both
earlier no-render gates reported **zero hard geometry failures** across 23 objects and 49
open visual, source-fit and orbit entries. The door surround and wall lamp have
soft procedural-pixel findings. The paired return reading is regenerated from
1180; both exporters report the same material bindings and door-art coverage.

The unlit preview is much darker than the source art. Material colour and the
physical wall-lamp rig need native fixed/free-camera review. The source fit of
the chest, barrel, ceiling and door surround, full orbit, both-character
gameplay, item/story state and performance remain open. This is a candidate,
not a room sign-off.

## Source barrel and lamp trial (2026-10-25)

An exact rebuild of the prior reading exposed a source mismatch that the
earlier no-render gate could not show: RC1181's aged yellow barrel rendered
grey from `lab-wall-ochre-mottle`. A room-specific yellow enamel albedo was
generated from RC1181 and upscaled through `build/texgen` to 4096². The source
candidate is `build/texgen/candidates/codex-storeroom-barrel-yellow-v1.png`
(SHA-256 `6540191ea79a0bf4c28b0016adc3587911ebcf0672e7c2ab9225dbef2d77e6ae`);
the ignored library tile is `assets/room3d-textures/codex-storeroom-barrel-yellow-v1.png`
(SHA-256 `77f90654317612b7cf1fc256cc5d3d944539ef2f4410fe75ec25e60a72621`).
Both paired readings use it. The new camera-1 preview and barrel orbit have a
yellow body rather than a grey one, but the offline preview is too dark to
establish the final lit colour; native lighting review remains required.

The current exact-mesh audit found the default wall lamp's ten open rim edges,
contradicting the earlier no-render hard summary. A closed bell fixture
removed that failure, but its nine-view orbit showed a much larger glowing
shade than RC1181. It was rejected. The paired readings now use the existing
closed `gas_globe` shape at 0.75 scale with an iron arm. All nine full-size
lamp views show a small wall source from each available angle, and the exact
geometry audit has no open edge. Its final native light pool remains to be
reviewed. The final exact-build focus orbit completed: ten rendered views
of `wall_lamp.0` were inspected. The small globe and iron arm stayed legible;
the light pool is still a native lighting check.

The original round table used procedural wood, which the paint audit counted
as 100% fallback. RC1180's dark typewriter table is now the existing turned
pedestal style, bound to the 4K iron material. Its eleven full-size orbit
views show the table, feet and typewriter from every available angle, though
the unlit table is too dark for a final material judgment. The final exact-build
focus orbit completed with ten more rendered views of `object.10`; no topology
or silhouette regression was seen. The 42% fallback
on the door was its procedural timber surround, while its original-art leaf
was already complete. Binding the default `wood` parts to the 4K warm
floorboard library material removes that failure without changing the leaf.

The exact final exports have 6,956 triangles and 8,622 compact vertices in
each alias. ROOM1180 and ROOM6180 each pass all 23 geometry and all 23 paint
audits with zero failures. The paired drum, timber and door-art textures are
byte-identical. The defect ledgers' hard columns are reconciled from those
direct exact-build audits. The combined no-render gate has now run against
both final exact exports: each alias has 23/23 geometry and 23/23 paint rows
without failures. It remains red on 44 source and 46 return visual-review
blockers, rather than a geometry or paint defect.
Full room orbit review, native lit source fit, modern/fixed
camera walks, story/item states and max-tick performance remain open. No
shared builder, main, or installed files were changed.

The 171-view full source orbit was generated from V6. Its contact sheets and
the shipped RC1180/RC1181 art exposed an item-box mismatch: the large wooden
chest was painted almost black with rusted iron and had only a small block
handle. The paired V10 reading uses the already modeled mansion item-box
shape, a 4096² figured-walnut body and its raised iron U pull. The first V8
trial projected a low-resolution front crop and was rejected; V10 uses the
library wood from every angle. Its offline camera-1 preview shows the new
front relief, though the unlit material is still too dark for source-fit
sign-off. V10's exact source and return exports each have 7,078 triangles
and 8,939 compact vertices. The paired no-render gates again have 23/23
geometry and 23/23 paint rows with zero failures; the visual and gameplay
blockers remain. Nothing is installed.

V10's item box was also rendered in the exact exported ROOM1180 mesh from six
available orbit poses. The new front handle and wood panels are present from
the available approaches, but every view remains too dark to judge its colour
against RC1181. The source background shows warm brown wood inside pale metal
framing. Native lighting and source-fit review remain open; the orbit alone
does not sign off this candidate.

## Native V10 checkpoint

The exact 7,078-triangle V10 source OBJ (SHA-256 `c7475b5a015ed52e15932c68eca883ba56773840d041acb7bab7d407ac19f883`)
was paired with the current one-source ROOM1180 lighting export (SHA-256
`32d989e7b92eef94da9770c39fa8443c54752e8e0eb149cba53526622f3c1ca4`).
The 32-bit baker generated `room-v1-183fcd77-4b657c8f.bin` in 1,069 ms.
The native Chris load used the exact mesh, one light and the cache; its two
close controlled captures loaded the timber, yellow barrel and other full
textures without a stream failure. A separate 16-waypoint room walk reached
all 16 fixed and all 16 modern points, with no divergence, findings, void
frames or mesh errors. The modern views confirm that the chest is wooden,
but its front remains much darker than the warm front shown in RC1181. A
forced long-boom contact view hit the room wall; it is not used as a gameplay
camera finding. The fixed QA captures appeared grey and cannot establish
material fit, so colour conclusions come from the native modern captures.

The remaining source-fit work is the chest front's pale metal frame and iron
U pull under the authored lamp, followed by the paired Jill/return native
walk, story/item route and settled frame-time check. No play-folder files
were changed for this candidate.

## Item-box floor-bounce trial

The source art's warm item-box front is poorly reached by the high south-wall
globe. A second, shadowless indirect sample under that existing fixture was
exported for both aliases (byte-identical `.lights`, SHA-256
`17430972...` in the trial) and baked against the exact V10 source mesh.
At the same Chris position and four yaws, the front's left/right sample regions
rose from RGB (17.1, 12.9, 10.4)/(17.9, 13.4, 10.8) to
(26.9, 18.5, 13.3)/(41.0, 27.4, 18.5) in the first frame; the plaster and
barrel remained essentially unchanged. The exact native run passed all nine
scenario steps, loaded the mesh and full textures, and hit the lighting cache.
The warm wooden front and iron pull are now legible in the modern view.

A separate `static_brightness` trial produced a new 7,078-triangle mesh but
pixel-identical native captures at all four yaws. That ineffective reading
change was reverted. The floor-bounce profile remains a private candidate;
source-fit, return/Jill walk, item interactions and performance still need
review before installation or sign-off.

## V13 weathered item-box frame

The enlarged RC1181 source shows a broad grey, weathered timber rail above
and at both edges of the walnut front. V10 had the wood and iron pull but no
raised frame. The paired readings now model those three rails with the existing
4096² `watergate-wood` library material, gain 2.2, while preserving the dark
iron handle. The frame is a separate closed solid with no projection. The
first rail trial had four open edges because ordinary boxes omit their bottom
face; `omit = []` fixed that exact audit finding.

The exact V13 exports for ROOM1180, ROOM1181, ROOM6180 and ROOM6181 each have
7,218 triangles and 9,086 compact vertices. Their two-light `.lights` files
are byte-identical (SHA-256 `7b68fd8b226afe05b2e107a448fd4f35e09855eca0515d684e3205a6a438c449`).
The current 32-bit baker generated shared cache
`room-v1-b68c1d79-ffe1a69d.bin` (SHA-256
`bd8a5c94753bacbaa047c987bc843b21e576230b355c1f9573083cff29f36ef5`);
all three other aliases hit it. The exact ROOM1180 and ROOM6180 no-render
gates have **24/24 geometry and 24/24 paint rows with no hard failures**.
Their 46/48 blockers are visual review rows, so neither room is signed off.

The native Chris source trial used OBJ SHA-256
`792424b0cc541a999ccf6a4bdb197b95c4faed6258f7a06165bdf652df979afc`,
passed 8/8 transport steps, loaded the two-light rig from the baked cache,
and streamed all seven full textures with zero failures. Its three full-size
modern captures were inspected. The frame now reads as pale weathered wood
against the warm walnut body, close to RC1181's contrast; the lamp pool,
barrel and plaster remain coherent. This is a material and source-fit
checkpoint, not the full free-camera or item/story review. The Jill and
return-room walks, 184-view source orbit review and settled whole-room frame
timing remain open. Nothing from V13 is installed in the play folder.

The V13 ROOM1180 Jill source walk subsequently reached all 16/16 waypoints
in both fixed and modern camera modes, with zero divergence, findings, void
frames and mesh errors (`build/1180-material-review/item-box-v13/qa-jill-source/room1180/report.json`).
Its 16-waypoint contact sheet was inspected: the weathered chest frame,
barrels, walls, door and lamp remain visible across the route. This clears
the Jill source walk only. The return variant, item/story interaction,
remaining orbit views and settled frame-time check remain open.

The matching ROOM6180 Jill return walk also reached 16/16 fixed and 16/16
modern waypoints, with zero divergence, findings, void frames or mesh errors
(`build/1180-material-review/item-box-v13/qa-jill-return/room6180/report.json`).
Its full contact sheet was inspected and matches the source route's chest,
lamp, barrel, door and wall coverage. The exact paired light cache hit
(`cached=1`, 111.6 ms background readiness) and all seven full textures
streamed without failure. This clears the two Jill room walks; Chris on the
V13 mesh, item/story interactions, the remaining close orbit views and a
quiet settled frame-time check are still open.

The matching V13 Chris source and return walks each reached 16/16 fixed and
16/16 modern waypoints with zero divergence, findings, void frames or mesh
errors (`build/1180-material-review/item-box-v13/qa-chris-pair`). The exact
two-light cache loaded, and both room loads streamed all seven full textures
with zero failures. The contact sheets show the item box and surrounding
layout throughout the route. However, in ROOM1180 modern waypoint views 14
and 15, Chris's hair appears saturated red and his face and vest much paler
than in the fixed view and earlier modern waypoints. The right and front
modern views show it most clearly; the left close view stays dark. This
camera-dependent actor colour needs a lighting review before visual sign-off.
The automated route report cannot detect that colour issue. Item/story
interactions, the remaining close orbit views and settled frame-time check
are also open; nothing is installed in the play folder.

## Actor-light bounce trial

The original floor-bounce sample at `[5600,-650,4650]` was 922 units from
Chris at the affected waypoint, closer than the item-box front. A private
lighting trial moves it to `[6000,-650,3550]`, shortens the range to 2300
and scales intensity to 0.40. Both paired `.lights` exports are byte-identical
(SHA-256 `b45f6e89753a4e953f51ad91f175382a4feb3668e96661742bb7f52abd544b7b`).
The current 32-bit baker made `room-v1-d46b0a3a-c6d1dc80.bin` for the exact
7,218-triangle mesh in 1,573 ms; ROOM6180 hit that cache in 163 ms.

An exact-position native Chris scenario at `(6352,5182)` with four yaw angles
passed all 9/9 transport commands on OBJ SHA `792424b0...` and streamed seven
full textures with zero failures (maximum upload tick 15.74 ms). The four
reviewed captures show dark hair and a dark vest, without the saturated red
and pale costume seen in the earlier ROOM1180 waypoint sheet. The chest,
frame, wall lamp and barrel remain visible. This is a promising private A/B,
but the baseline run with the same scenario has not completed because other
owners' GPU jobs held the shared lock. Do not treat the colour comparison,
item-box source fit, return variant or performance as signed off yet. The
play folder and main have not changed.

The baseline subsequently completed on the same OBJ SHA `792424b0...`,
Chris position `(6352,5182)`, four yaw angles and 9/9 scenario steps; seven
full textures streamed with zero failures. Both four-view contact sheets were
reviewed at full size. Chris's hair and vest are dark in **both** profiles:
the isolated baseline does not reproduce the red/pale colour seen in the
earlier long waypoint run. Across the exact four captures, changing to the
compact bounce alters the actor crop by only about 2.5–2.9 RGB levels on
average, while the item-box crop changes by about 9–10 and its front becomes
visibly darker. The compact bounce therefore fails its intended benefit and
was reverted in the authored profile to the prior `[5600,-650,4650]`,
intensity 0.95, range 3200. The earlier waypoint colour anomaly still needs
a controlled replay; this A/B neither explains nor clears it. The trial
exports/caches remain ignored QA evidence, not an install or sign-off.

The long route already provides the missing camera control. At ROOM1180
modern waypoint 14, the player remains near `(6352,0,5261)` at angle `3076`
while the QA driver takes four views. Views `v0`–`v2` show red hair and a pale
vest; `v3` shows dark hair and vest. The log keeps RDT camera `1` and the
same two-light room rig throughout, while the modern camera moves from about
`(3998,-2987,4539)`/`(6439,-2987,2878)` to `(5747,-2987,7648)`. The
isolated four-yaw scenario also used the same executable, OBJ and baseline
`.lights` hashes, but its modern camera stayed near `(5732,-2987,7565)`;
it changed actor yaw, not the camera view. That is why it did not reproduce
the red/pale result. This narrows the remaining issue to the modern view of
the actor under the RDT/TMD light setup, rather than the new room bounce.
It is a cross-room actor-light review item; changing ROOM1180's wall lamp or
bounce to compensate would darken the item box without fixing the view.

### QA source-view ordering hypothesis (2026-10-26)

Reinspection of the waypoint-14/15 contact sheet shows that the wall and item
box brighten with Chris in `v0`-`v2`; this is broader than an actor-only
colour change. The session contains `vsN` source-ID captures, so its QA mode
had source shots enabled. In `QaMode.cpp`, the normal `vN` shot was requested
and `Room3D_SetSourceView(true)` followed on the next tick without waiting
for the screenshot backend to consume the first request. The source view
explicitly clears modern lighting in `Room3D.cpp`. An isolated source fix at
`fix/qa-source-shot-order` waits for each pending `g_testShotName` to clear
before toggling diagnostic view. This **may** explain the bright actor and
room frames when a capture is deferred; it has not yet been built or replayed
because the user paused testing until 13:51 UTC. The room's baseline rig is
unchanged. Replay the same waypoint route with the fixed QA executable and
source shots on before treating this as a renderer or lighting defect.

### Exact route replay after capture-order fix

The QA fix `d96644fd` is now on `main`. Its focused regression and platform
check passed, the full 1,073-test suite passed (two skipped), and the Windows
cross build passed. With the fixed executable and the same V13 mesh, Chris
reached all 16 fixed and 16 modern waypoints at 1,000-unit spacing, with no
blocked/diverged stops, void frames or mesh errors. Source-ID captures were
enabled. The modern waypoint-14 actor is now dark in views 0–2, matching the
source-view-off control; the old red-haired/pale capture there was a QA
capture-order artifact. At waypoint 15, however, hair and vest remain bright
in the corrected source-on and source-off runs. That is a real lighting
finding, not settled by the QA fix. A same-route lower-bounce A/B is pending;
the authored ROOM1180 rig and the play folder remain unchanged.

The source-view-off control also reached 16/16 fixed and modern stops and
kept the bright actor at waypoint 15. A first compact-bounce replay was
invalid as an A/B because the QA fixture had copied the baseline `.lights`
alongside its V13 OBJ. The corrected replay used the exact V13 OBJ hash
`792424b0...` and the compact `.lights` hash `b45f6e89...` from the private
trial, again reaching 16/16 in both passes. Its waypoint-15 actor remains
red-haired and pale; the nearby item-box front becomes darker. Moving and
lowering the floor bounce therefore does not solve the surviving actor
colour issue. The authored baseline rig remains unchanged. Review the
model's modern-light response or the south-wall lamp separately; this is
still an open visual sign-off item for ROOM1180.
