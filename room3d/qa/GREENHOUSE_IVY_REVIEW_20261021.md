# Greenhouse ivy component review, 2026-10-21

The leaf-local mapping component is verified. ROOM10C0/60C0 is **not accepted
or installed** as a finished room.

Private artifacts under `build/mansion/game-goal-10c/qa-ivy-palmate-v3/`:

- Both exports: 120,632 triangles, 178,789 compact vertices. Source geometry
  and vertex colours exactly match the preceding UV experiment. Source/return
  geometry, material files, rig and cameras match after filenames and the
  title comment are normalized. All 21 material images match byte for byte.
- Source OBJ SHA256:
  `c7ec736831e25c3b08232fb09732f0e2cf53e1d9f773227aeb187b888a62ab32`.
- Return OBJ SHA256:
  `b636f097841ec3f3ed238591bd2d558d81a583d5c137d900cf8758013ac25bb2`.
- Source topology and paint audits: 223 entries each, no failures. The full
  gate **fails** on 446 unreviewed status/orbit ledger entries. Those were
  retained, not waived. The return's full gate remains unrun; export identity
  is a component invariant, not a replacement for final room review.
- Chris/source and Jill/return: 40/40 native commands each, six fixed views
  and three free-camera contact views. All 18 lossless 1280x960 PNGs reviewed
  at full size. This is camera/material inspection, not a movement route or
  story/event play-through. Modern camera, interpolation and SMAA requested;
  the SMAA support file was staged. No new GPU activation trace was taken.
- Exact installed executable SHA256:
  `1c9a3e96765cb6c7f9684736ccc12c27d2cd039d2361152065ba01717670e7db`.
  Both receipts and the retained executable archive match it.

The whole-leaf texture removes the earlier world-axis stripes. It does not
solve the angular maple-like silhouette or the conspicuously regular vine
rows. The 4K texture's edges do not tile seamlessly; it is restricted to one
complete image per separate closed leaf.

Other visible defects remain: hard/coarse window shadows, bright tan room
balance, primitive bust, unfinished shield/unique details and the very
pixelated original fountain water sprites. The private energy-conserving
32-node window-aperture follow-up is reviewed below; the full room remains
unfinished.

Performance is still open. During these capture/camera-changing runs the
post-stream median counters were 60.25 FPS (Chris) and 60.2 (Jill), but maximum
frame intervals were 84.82 and 100.24 ms. These include capture/transition
perturbations and do not prove steady pacing. Source texture preparation took
15,432.7 ms, maximum render-thread preparation tick 6.99 ms; return took
4,984.4 ms / 11.07 ms. Both loaded 21 full textures without failures; cached
lighting preparation took 163.7 / 106.7 ms. Cold/warm streaming and continuous
frame pacing still need improvement and isolated measurement.

After review, 1,453,954,432 logical bytes of duplicate native staging and raw
PPMs were removed. Canonical exports, the exact executable archive, all 18
reviewed PNGs, configuration, logs, full pixel/file hashes and reconstruction
manifests remain. No authoring work, play-folder assets or user configuration
was removed.

## Window aperture follow-up

`greenhouse-window-area-v1/` retains the exact same geometry and material
images, with sixteen samples distributed over each actual window pane, eight
units towards the room from the glazing. Each parent window retains intensity
3.8. All 44 existing public mansion rigs export byte-identically; this mode is
opt-in (2153fac), with 858 tests and the Windows build passing.

Chris/source native inspection passed 40/40 commands. All nine 1280x960 PNGs
were reviewed: foliage/ceiling occlusion is softer and the coarse point-window
wedges are reduced. The source-reviewed profile is checkpointed privately in
`room3d/43-greenhouse-wip` at 53c67d6. It is not installed; the new rig's return
native review and isolated pacing checks remain open, along with all previous
room fidelity and gameplay blockers.

Both exports resolve to verified cache key `room-v1-a8a90cd3-65a34581.bin`.
The offline source bake took 39,264.9 ms; the return verified a warm read in
86.93 ms. Native preparation reused that cache in 85.0 ms. Texture preparation
took 6,411.2 ms, maximum preparation tick 11.18 ms. These observations do not
prove the latency/pacing goal. Another 721,072,678 logical bytes of duplicate
native staging/raw frames were pruned after pixel-identical PNG conversion
and review; nine PNGs, logs, manifests and canonical exports remain.
