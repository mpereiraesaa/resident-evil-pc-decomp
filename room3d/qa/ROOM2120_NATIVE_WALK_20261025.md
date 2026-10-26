# ROOM2120 native traversal and preview checkpoint

Private candidate only; no main merge or play-folder install. The two runs
below used the terrace mesh before the pending sapling and ivy source edits.

- Broad Chris QA walk, 1000-unit waypoint spacing: 18/18 fixed-camera and
  18/18 modern-camera waypoints reached, 42 inspection frames, zero blocked,
  diverged, void, floor or collision findings. This used an older Windows
  executable and a fixture copier that omitted `.r1p` companions, so its
  early pale preview frames do not establish current-main visual quality.
- Focused current-main Chris run: current play executable SHA-256
  `739d63ac3306158cb5a8d491356fffaf6e328cadefbd8be73ac2020b2929f1bf`,
  main QA runner with preview companions, modern camera, 9/9 scenario steps,
  mesh loaded. All 14 preview maps appeared at 512 pixels in their long
  dimension (forest 256×512), with no 1×1 placeholder phase. Preview read,
  decode and upload completed in 297 ms wall time; mesh/material preparation
  took 600 ms. Ten full textures streamed in 20,025 ms cold with zero
  failures and `RE1_PROFILE` max tick 11.06 ms. Captured frames before and
  after the stream show textured plaster, window and ivy. The east wall is
  still substantially darker than the HD source; localized light belongs
  to the room lighting pass.

These runs establish the route and current preview path, not complete
acceptance. Jill/ROOM7120, both story and flag variants, source-camera and
whole-room free-camera review, the latest botanical changes, lighting and
full-size gate sign-off remain open. Temporary frame dumps and texture caches
can be discarded after this receipt.
