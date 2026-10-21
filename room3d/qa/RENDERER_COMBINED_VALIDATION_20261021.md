# Combined renderer validation (2026-10-21)

The combined renderer avoids shading opaque room pixels hidden behind other
room faces, rejects actor-shadow rays that cannot reach a capsule, and reuses
fog samples across locally validated perspective depth planes. Thin edges
retain the exact fog march. Physical source counts, four shadow taps, fixture
energy, dust and fog remain enabled. Optional asynchronous D3D11 timestamps
provide diagnostics without waiting on GPU query completion.

Validated code commit: `c6f5376`, including main `bd1a1e4`. The clean validation
worktree excludes the greenhouse draft. Its Windows executable SHA-256 is
`56f5e90d2ded594213a510f2fdeaac754fdf0da2717d899b78693ec9fbbb5d17`.

- All 843 tests passed in 218.210 seconds under the root GPU lease.
- Windows cross build and the platform-boundary check passed; all nine DXBC
  caches match their shader sources. The plane-fog change also passed the
  Linux build and production GL GPU checks at 1280×960 and odd 641×363, including
  dense 64-source/D24, foreground, thin-edge, HDR and uniform-buffer cases.
- Nine native Windows renderer scenarios completed 178 commands at 1280×960,
  with the play HD mods, interpolation and the SMAA support file staged.
  SMAA activation was separately confirmed by the matched backend GPU trace
  (about 0.14 ms/frame, versus about 0.002 ms with the support file missing).
- All 39 retained full-size PNGs were reviewed. The scenarios cover deer-room
  Chris and Jill return, classic mode, inventory open/close, selected warm-B
  lower hall and gallery, the opal-globe corridor, study Chris and Jill return.
  These are frozen-fixture renderer checks, not complete room play-throughs.

The first classic attempt timed out because the private harness waited for
3D texture readiness while classic mode rendered the original background at
about 60 FPS. Only that readiness condition was corrected; the failed receipt
was retained, and the fresh retry completed all 18 commands. Flat-grey source
diagnostic captures are intentional material/projection-ID views, not missing
game backgrounds. Inventory open/close has both log transitions and a reviewed
open-menu image plus the restored world image. One final periodic capture was
truncated during bounded test cleanup and is excluded from evidence.

Private receipts and image hashes are in
`build/mansion/game-goal-10c/renderer-regressions-combined-smaa/batch-review.json`.
After review, raw captures were pruned; the compressed evidence remains.

## Performance and room gates remain open

The same study rig's component checks held medians 47.1/57.2 FPS on the older
main-based renderer versus 60.1/60.15 on the optimized candidate. Those holds
still contain transient long frame intervals, and do not establish the full
smooth-play requirement. The deer-room actual-resolution gate also remains
below target (latest plane candidate 59.1/56.0 FPS with SMAA inactive). The
new active-SMAA native scenarios are regression checks, not replacement timing
holds or evidence of 60 FPS everywhere.

The hall's coarse upper-wall/ceiling shadow edges and fixture silhouettes are
still visible. Study legacy props and blocked waypoints, deer geometry/cloth,
room streaming latency, glass support, and the whole-mansion both-character
play-through remain open. Publishing these tested renderer improvements does
not mark any of those requirements complete. Lighting installation and exact
current-main executable installation retain their own backup and verification
steps.

## Installed checkpoint

Root main `b70815c` was rebuilt separately. Executable SHA-256
`1c9a3e96765cb6c7f9684736ccc12c27d2cd039d2361152065ba01717670e7db`
completed an additional quiet study check: 24/24 commands, five full-size
captures reviewed, no competing observations, fixed medians 60.2/60.1 FPS,
maximum frame intervals 35.82/34.53 ms. It and the SMAA support asset are
installed with backup `build/room3d-playtest/backup-20261021-103357-renderer-b70815c`.
The play config hash is unchanged. The study lighting component was installed
separately after matching all frozen geometry/material preimages; its report
records the backup and remaining room gates. The deer lighting is still pending.
