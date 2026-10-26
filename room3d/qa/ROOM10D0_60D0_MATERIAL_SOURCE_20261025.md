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
