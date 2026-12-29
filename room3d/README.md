# Room 3D corrections

Portable manual corrections for the reconstructed room meshes, plus the review
state of every room. Nothing here is a game asset: the files hold object
identities, transforms, parametric additions and content hashes only. Players
supply their own purchased game files; the automatic export and the replayed
corrections are generated locally from them.

- `overrides/ROOM1180.json` — one override file per RDT, written by
  `tools/room3d_overrides.py` (`init`, `add`, `replay`, `check`, `compare`).
  `python tools/batch_room3d.py ... --overrides room3d/overrides` replays every
  file into `<out>/corrected/<room>/` after the automatic export.
- `status.json` — review status (`unreviewed`, `needs_work`,
  `visually_approved`) and, separately, gameplay validation (`not_validated`,
  `validated`, `broken`), maintained with `tools/room3d_rooms.py status`.
  `tools/room3d_rooms.py catalog` lists unique layouts versus scenario variants.

See "Portable overrides and replay" in `docs/ROOM3D_FOUNDATION.md`.

## Walkable stairs

`stairs/` contains route hints for revised stair layouts. The runtime needs
generated `.stairs` sidecars beside the matching meshes; modern camera mode
alone cannot replace the original stair transitions when those files are absent.
`tools/room3d_readings_batch.py` regenerates navigation after installing a stair
room, including its connected destination and both character variants. It
reports an error if the connected meshes are missing or the route needs fitting.

To repair an existing main hall installation (including return stages):

```sh
python3 tools/build_stair_navigation_mod.py \
  --assets /path/to/assets/USA --meshes /path/to/mods \
  --rooms 106 606 --out /path/to/new-navigation-export --install
```

This installs eight profiles for ROOM1060/1061, ROOM2030/2031 and their stage-6/7
counterparts. Restart the game or leave and re-enter the room afterwards.
Fingerprints bind both ends to the exact installed OBJ files; regenerate after
geometry changes. Other stair layouts still require their own supported route
hints and live traversal review.

## Pending room polish

[QA_PENDING.md](QA_PENDING.md) records the 11 stage-3/stage-5 rooms still
awaiting a completed polish pass and live walk review as of 2026-10-16.
