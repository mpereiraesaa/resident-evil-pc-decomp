# ROOM1170 / ROOM6170 gallery candidate, 2026-10-25

Private branch: `room3d/codex-1170-material`. This is a geometry and partial
material candidate, not a room sign-off and not installed in the play folder.

## Source observations and change

The old reading projected every painted surface and omitted the gallery's
framed canvases and visible black spotlight cans. The seven paintings were
placed on the two faces of the central wall from the original Stage 1
`RC1170` cameras 0, 1, 3, and 4. Each picture leaf is rectified from its own
source camera; all seven leaves reported 100% source coverage. The black cans
follow the reading's existing lamp positions. Gallery floorboards, ceiling,
frame wood, and door use library textures in `static_paint` mode.

The wall plaster and olive knotwork dado still use source-art tiles. A trial
with available 4K library surfaces made the wall too pale and the dado blue;
that trial was rejected after looking at all eight fixed-camera previews.
Two trial rail pipes crossed the overhead views and paintings, so they were
removed as well. The exact rail path remains an open source-fit task.

## Bounded checks

- Final build: ROOM1170 and ROOM6170 each have 11,362 triangles, 29 audited
  objects, and 0 hard geometry audit failures.
- Geometry, UV, normal, and face records match exactly between variants:
  SHA-256 `e76d6ab76a07d444ab23eb2de92bbfa4de8f494e6566d3f0b27a8e27acd630a1`.
- The source/final contact was reviewed at full size, including cameras 2–5
  where the rejected rails obscured art. Final Chris contact:
  `build/room1170-material-v4-contact.png`. Final build directories are
  `build/room1170-material-v4` and `build/room6170-material-v4` in this
  worktree.
- `tests.test_room3d_reading` and `tests.test_room3d_quality_tools` passed:
  199 tests. `room3d_sync_returns.py --check` reported no stale copies.

## Still open

- New source-matched 4K wall plaster and olive knotwork dado, plus full
  material inspection from free camera angles. The source tiles are only
  0.34 and 0.29 pixels per room unit respectively.
- The painted domed ceiling, correctly fitted spotlight rails, corner
  pilasters, and hatch relief.
- Real door art/opening review, complete orbit/paint gate and object-close
  inspection, native Chris/Jill walk, item/return/story states, final 32-bit
  texture and frame-time performance, modern lighting rebake and acceptance.
