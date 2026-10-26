# ROOM10D0/60D0 private material source checkpoint — 2026-10-25

Branch `room3d/codex-10d0-material` from local main `c0c639e0`. No play install or main merge.

The two HD views, `assets/hd-backgrounds/Stage1/RC10D0.webp` and `RC10D1.webp`, show one continuous warm olive-brown mottled stone family across the walls, floor, ceiling and half-round column, with no joints. The pale skirting and column plinth are calm cream stone. The dark red door and brass handle are unique room art, not a repeating stone finish. Camera 0 sees the ceiling and walls at grazing angles, where the old 900-unit camera-patch exemplars could smear and repeat.

Both paired readings now opt into `static_paint`, compact OBJ output and `door_art`. The repeating `plaster`, `plaster.floor`, `plaster.column` and dark ceiling material use the shared 4096² private `codex-tiger-mottled-brown-stone-v2` carrier at a 2600-unit tile scale; the dark variant has gain 0.55. The mouldings use the calmer 4096² `plaster-tan-70c0` carrier at 1300 units. The door and column remain excluded from broad camera projection; the door's own art path is enabled so its unique leaf can be sourced separately. Geometry, door location, sconces and the lighting rig were not edited.

The stone carrier SHA-256 is `edecd3bee6e8fb4e783682317bd4f03ff777e3a300abaaba355f50f9934bcbcc`; the pale carrier SHA-256 is `c6f383d3097154a2644441d0be7b8ae2f08423940937f4f4ca55c8657aeaf8e1`. These ignored assets live in the main workspace's `assets/room3d-textures`, not in this private worktree. `tools/room3d_reading.py:texture_library()` walks parent directories and resolves that main library automatically from this worktree; both file names were found there, so no copy or symlink is needed while this layout remains. `room3d/qa/MATERIAL_CANDIDATE_REVIEW_20261024.json` approves the brown stone only as a private prototype; its source fit, tiling and in-room look remain open.

Source checks: both TOML files parse; their values are identical after room/title normalization; all named material files exist at 4096² with the hashes above; `tools/room3d_sync_returns.py --check` reports `stale: none`.

The first private ROOM10D0 export from this revision produced 3,616 triangles
and 3,678 vertices. Its geometry audit found 10 objects and zero hard
failures. The unique door leaf recovered only 63% usable pixels from its own
HD art. Fixed-camera previews 0 and 1 were inspected against RC10D0/RC10D1:
the broad central/recess area appears as a nearly flat tan plane and the
near-ceiling stone and half-round column show conspicuous banding. The
candidate remains held for publication. The preview uses the offline
renderer; verify the cause in the material UVs/lighting and then in native
gameplay before treating it as a final visual result. The ROOM60D0 export, no-render paint gate,
character routes and performance are still open.

The flat central wall and striping in that preview are not reliable texture
evidence. `tools/room3d_preview.py` clamps UVs into `[0,1]` at lines 163–164,
while this room's OBJ has repeated wall UVs above 1 (for example wall.3 has
`vt 1.4519 ...`) and its MTL explicitly requests `re1_sampler linear_wrap`.
The exported 4K `plaster.png` visibly contains mottled detail. The runtime
and `tools/room3d_render.py` repeat that texture instead of clamping it.
The preview cannot decide whether the material is source-matched or whether
the real renderer has bands; a wrap-correct render and native camera review
are required before rejecting or accepting this pair. The door's measured
63% art coverage remains a separate defect.

A wrap-correct 640x480 diagnostic of camera 0, using 512-pixel copies of the
exported 4K maps, is in `build/10d0-study/preview-512/camera0-wrap.png`.
The central wall, side walls, ceiling and column now show mottled detail
instead of the old flat tan plane and UV-edge streaks. This confirms the
offline preview's clamping caused those specific artifacts. It is a
downsampled, unlit diagnostic: the original camera art has much stronger
shadow and a softer, more directional brown pattern. Colour/source fit,
door-leaf reconstruction, the ROOM60D0 export, native review and performance
remain open. The redundant full-size preview job was cancelled while it was
still waiting for the shared memory lock; it wrote no artifact.

The paired ROOM60D0 return export subsequently completed in
`build/10d0-study/return-candidate/built/room60d0`: 3,616 triangles and
3,678 vertices, with no projected faces in this static-paint room. Its MTL
matches the source after room-ID normalization, camera and light sidecars are
byte-identical, and all room material and door-art PNGs match byte for byte
(for example `plaster.png` SHA-256 `abcbf0272bde...` and `doorart-0.png`
`fb65fef77155...`). `room3d_sync_returns.py --check` reports no stale
readings. The builder also staged ROOM60D1. These are paired export and
asset-identity checks, not a return-room gate or gameplay sign-off: the
63% source-art door, material source fit, native views, both-character walks,
story actions and frame timing remain open.

## Source-only door repair candidate (2026-10-26)

Full-size inspection of the old `doorart-0.png` shows that the missing 37%
is chiefly the black upper strip; a narrow photographed plaster strip also
survives at the right edge. Both paired readings now request two local
`art_repairs`: stretch a visible dark-red panel sample into the missing top,
then copy the visible right stile over the plaster edge below it. These are
source-only edits made during the user's one-hour test pause. No exporter,
geometry audit, game run or visual validation has been performed on this
candidate. The exporter may reject a patch if its source rectangle contains
unknown pixels; if it does, tighten the source rectangle before revising the
art. The handle and intact lower panels should remain untouched. The old
3,616-triangle/63%-coverage receipts above apply to the prior version only.

## Paired door repair and casing check after the pause

The rebuilt leaf uses the dark red panel visible in RC10D0 to fill its cropped
top and right edge; the brass handle and lower panel retain their source
pixels. The exporter still reports 63% *direct* coverage because the repair
copies already visible pixels within the same leaf. The nearby casing is a
separate `wood` mesh material. Its earlier procedural finish caused the
door.0 paint audit's 31% fallback finding; both paired readings now give it
the existing `mahogany-red-7170` library carrier at a dark 0.32 gain.

The final private V4 exports are `build/10d0-study/door-repair-v4` and
`door-repair-v4-return`: each has 3,616 triangles and 3,678 vertices. Both
geometry audits pass 10/10 objects, and both paint audits pass 10/10. Their
eight PNGs, including the rectified leaf and the casing, match byte for
byte; camera and light sidecars match, and return readings are synced.
The fixed camera-0 preview was inspected against RC10D0. The broad central
wall is still brighter and flatter than the source in this unlit preview;
native lighting, oblique door close views, both-character routes, story
actions and frame timing remain open. No play-folder install or main merge.

### V4 native paired walks

Private Chris and Jill QA sessions used the exact V4 source and return
meshes, the current paired `.lights`, and the QA capture-order executable.
At 500-unit planner spacing each character reached all five fixed-camera and
five modern-camera stops in ROOM10D0 and ROOM60D0: no blocked or diverged
stop, mesh error, void frame or plan finding. The two characters' contact
sheets were reviewed across all five stops in both rooms. The leaf stays in
its dark casing; no black cutout or photographed plaster is visible in these
route views. The lighting is warmer/brighter on actors near the Stage 1
sconces than in fixed camera, especially Chris's hair and Jill's pale
uniform. This is a cross-room modern actor-light question, not evidence of a
mesh collision or door-art failure. An oblique close door view and the
event-enabled door/tiger actions remain to be checked before visual sign-off.
The first 1,200-unit smoke plan covered only one stop per room, so it is
superseded by the five-stop walks. No play install or main publication.

The first separate close-door scenario was invalid for room sign-off: its
runner parses `--room` in hexadecimal, and `--room 13` loaded ROOM1130's RDT
with the V4 tiger mesh renamed into that fixture. Its 10/10 transport result
and four images are discarded.
The five-stop paired walks above used the correct ROOM10D0/60D0 RDTs.

The corrected ROOM10D0 close-view run loaded the exact V4 mesh and RDT,
kept the player at `(5300,0,3000)`, and completed four yaw captures. The
view toward the exit shows one recessed leaf, brass handle and matching dark
red casing without a photographed plaster strip, missing geometry, duplicate
panel or exposed wall. The leaf is very dark, consistent with RC10D0's
shadowed door. Two event-enabled X-key interaction trials used the correct
ROOM10D0 RDT and V4 mesh, placing Chris at `(5300,0,2350)` with yaw 2048
then yaw 0. Collision moved him to z=2654, within the original slot-0 action
box at x=4600..6400, z=1800..2700. Neither trial left room 0D. This was a
test-input mistake: X is the default aim binding; Enter or Space is the
action key. With yaw 0 and Enter, the log shows `[roomtrans] door animation
bypassed: skip=1 seam=0 source=1:0D destination=03`, followed by stage 1
room 03 and Chris at the RDT's arrival `(8600,0,15000)` yaw 1024. The
runner's `passed` field asserts scenario transport and mesh load only; the
logged room transition is the door-action evidence.

The door is still a private candidate. Against RC10D0, the camera-0 model
preview has broad, even wall illumination and barely shows the two overhead
candle fixtures that are prominent in the source view. The bright modern
actor near the sconces and the room's story/tiger action also need review.
Neither the source fit nor frame-tick gate is signed off. No play-folder
install or main publication.

### Overhead candle position trial (unaccepted)

The existing south and north wall sconces project outside camera 0 at roughly
`(-107,-71)` and `(687,139)` on its 320×240 image. RC10D0 instead shows two
three-candle overhead fittings around `(85,16)` and `(255,31)`. Inverting the
original RDT camera at candle height `y=-4800` gives trial centers
`(5158,3778)` and `(5141,4644)`. Both paired readings now replace the wall
sconces with small three-arm candle fixtures at those locations, with lower
per-candle intensity. The fixture shape, paired export and native light have
**not** passed review; V4 remains the measured candidate until this trial is
built and compared with both source views.

The V5 ROOM10D0 export reached 5,508 triangles / 8,032 vertices. Its camera-0
preview put the fittings at the intended horizontal positions, but the generic
chandelier's long baluster and arms extend far down the image, well beyond
RC10D0's compact triple-candle fixtures. V5 is rejected. The next trial uses
short brass rails, individual cups and wax candles assembled from existing
reading primitives at the same measured centers; it keeps a thin suspension
rod to the raised ceiling. Its two group lights precede the old disabled
column-fill source, so the private profile now disables `light.2` rather than
`light.0`. This V6 geometry and rig remain unreviewed pending paired export.

The V6 pair exported at 3,368 triangles / 3,216 vertices each. The OBJ bodies
match after their room-specific headers; all eight PNGs and the `.lights` and
`.lighting.json` sidecars are byte-identical. In camera 0 the six candles now
form two short groups at the source positions; camera 1 does not acquire a
stray fixture. The two-light rig exports at 0.6 intensity per group and the
old column fill is absent. The geometry audit found 22 primitive failures on
each alias solely because the new pipes, cups, candles and flames had 6–12
sides; every open-edge, floating, intrusion and door check passed. The V7
trial raises those round parts to 16 sides and is awaiting rebuild. The V6
pair has no paint, native actor-light, story-action or settled frame gate.

### Private V6 native lighting comparison

The same 3,368-triangle V6 mesh (SHA-256 `17b4a992...`) was replayed from
`(5300,0,3000)` at four yaw angles under the two ceiling sources alone, then
under those sources plus one soft wall bounce. Each scenario completed 10/10
commands and loaded the exact mesh. The two-source version left Chris and the
lower walls almost black. With a 0.48-intensity warm bounce at
`(5150,-3000,4300)` and `static_shadow=false`, the walls become legible;
Chris reads as warm rather than washed out from yaw 2016 and 3072. His face
stays darker at yaw 0 and 1056, as it turns away from that returned light.
The door remains recessed and dark, with a visible brass handle. This is a
candidate for V7, not a full-room lighting sign-off: the close player poses
do not cover all camera positions or the return room.

The bounce trial loaded three lights, finished background preparation in
1.48 s, streamed four full textures with zero failures, and its last settled
`[profile-frames]` window ran at p95 17.83 ms, max 18.28 ms, 0/121 over
25 ms. Earlier windows include capture and lighting-preparation stalls, so
these figures do not replace a capture-free paired walk's maximum tick.

### Compact fixture V7 paired export and native close views

The 16-sided V7 fixtures exported in both readings at 5,936 triangles and
4,776 vertices. The OBJ bodies match after the three room-specific header
lines; the eight image files, `.lights` and `.lighting.json` match byte for
byte. Camera-0 software preview puts both three-candle groups near the
source's ceiling fittings, with a short brass rail and cup under each flame;
camera 1 has no stray fitting. Compared with RC10D0, the reconstructed
fixtures remain simpler and a little lower in the preview, but no longer
have V5's oversized hanging balusters. Geometry and paint audits are queued.

The private V7 mesh and three-source rig loaded in native Chris ROOM10D0
(`bf9b97ed` OBJ prefix). A 12-step close-view scenario completed 12/12,
including player yaw 0, 2016 and 3072 and two fixed-view commands. The five
reviewed captures show legible mottled walls, a still-dark tiger niche and
Chris receiving warm light on the sides facing the candles; there is no
bright spill or new wall/door seam in those views. The close camera does not
show the ceiling fixtures, so their native appearance remains unreviewed.
Cold lighting preparation took 2.094 s (`cached=0`); all four full textures
streamed with zero failures. The last settled 121-frame window ran at p95
18.49 ms, max 19.99 ms, zero frames over 25 ms. Earlier windows include
capture, room preparation and pacing stalls. A capture-free paired walk is
still required for the frame-tick gate; the V7 room is not published.

Both V7 geometry audits and both paint audits now report 30 objects with
zero failures. The paired Jill ROOM60D0 native close-view run loaded the
matching 5,936-triangle return mesh (`012225af` OBJ prefix) and completed all
six commands. Two reviewed Jill views show the same walls, niche and warm,
subdued actor response as the Chris run. Cold lighting preparation took
2.461 s and the four full textures streamed with zero failures. The last
window, still affected by this short capture sequence's pacing, measured
p95 24.12 ms and max 25.49 ms (2/121 above 25 ms); it is not a settled
capture-free performance measurement. Paired QA walks are next.

The V7 paired QA walks have now completed in a staged mod set, for Chris and
Jill separately. Each character reached the one planned waypoint in both
ROOM10D0 and ROOM60D0 under fixed and modern cameras: no blocked or diverged
stop, mesh finding or void frame. All four contact sheets were reviewed. The
fixed camera shows both compact three-candle groups in their source-facing
ceiling positions; the modern views show warm, readable actors and no camera
entry into the walls at the planned stop. The room is too small for the
planner to produce more than one stop, so this walk does not prove every
interaction or free-camera angle. Chris's first room cold lighting prep was
1.522 s; the return hit the prepared cache in 89 ms. Both streamed four
textures with zero failures. The walk's frame samples include captures and
room-change work, so a separate capture-free steady-state timing run remains.

The event-enabled tiger inspection was also checked on V7. Chris approached
the statue from `(3900,0,4300)` facing west; the original collision settled
his centre at `(4844,0,4562)`. Enter advanced the original room action and
displayed the tiger's red-eye/blue-eye inscription. The same input and camera
mode switch displayed that message in both modern and fixed modes. Both
modes also put part of Chris's low-poly foreground model across the bottom
of this close-up, so the odd framing is inherited from the action camera,
not specific to the V7 room geometry. The statue action itself works; that
camera presentation remains a separate visual limitation.

The capture-free Chris ROOM10D0 replay completed five control/inspect steps
with no screenshots or camera switches. After cold preparation and streaming,
the final settled `[profile-frames]` window measured p95 17.96 ms, max
18.24 ms, with 0/121 over 25 ms. Ten consecutive late 121-frame windows
also reported zero frames over 25 ms; their maxima ranged from 18.09 to
20.40 ms. This supports the steady rendering gate on the tested machine.
The cold preparation and room-change windows are excluded from those settled
figures and remain separately documented above.

The V7 orbit gate rendered all 30 source objects. Every sheet was reviewed,
including the door, floor, four walls, two columns and both three-candle
fixture groups. No open edge, misplaced fixture, paint seam or camera leak
was visible. ROOM60D0 has the same OBJ body and texture bytes after its
room-specific headers, so those source orbit views cover its identical
surfaces. Both defect ledgers record the review; rerunning the no-render gate
reported 30 objects and zero blockers for each room.
