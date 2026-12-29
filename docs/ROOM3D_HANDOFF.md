# Room3D handoff: polishing the rest of the mansion

Written 2026-10-18 after two days of the user walking the main hall, the
dining room and the tea-room passage in game and sending screenshots. It
records what is done, how the pipeline works now, and the lessons that cost
the most. Read it before touching any room. `docs/ROOM3D_QUALITY_PLAN.md` is
the plan behind the tools; this is the practice.

## 1. Where things stand

Local `main` (not pushed; never push to `origin`, the user's fork is remote
`fork` and pushing waits for the user's word):

| Area | State |
|---|---|
| Main hall 1F/2F (ROOM1060, ROOM2030, returns 6060/7030) | One model for both storeys, static paint, real doors, widened (walls 600 out, colonnades 900 in), walkable stairs full width. The user likes it. |
| Dining room 1F/2F (ROOM1050, ROOM2020, returns 6050/7020) | One model (gallery storey merged as level 1), static paint, paintings/tapestries/shield/ceiling medallion from the art, real doors. The user: "looks amazing". |
| Tea-room passage (ROOM1040, 6040) | Real doors; three wooden doors borrow the hall gallery's lit door (`art_from`), the red one keeps its own art. Rest of the room is the old projection paint. |
| The other ~150 rooms | Old pipeline: projected paint, flat procedural or projected doors. **This is the work left.** |
| Stairs flicker | Fixed by Codex (eaf20da, held presentation across the async room load). |

The play folder `build/room3d-playtest` matches `main`; `run.sh` launches it
(Wine, NVIDIA PRIME). Backups of every install are in
`build/room3d-playtest/backup-*`.

## 2. Who owns what

- **Claude (lead)**: worktree `build/room3d-publication/31`, branch
  `room3d/31-portable-overrides`, the room pipeline (`tools/room3d_*`), the
  readings, merges into `main`, the play folder.
- **Codex**: modern gameplay (`src/game/ModernStairs.cpp`, `DoorSystem.cpp`,
  `ModernCamera.cpp`), QA inspection, navigation.
- **`main`** is checked out in the repository root (since 2026-10-20; the
  `build/qa-inspect` worktree is gone, its logs are in
  `build/qa-inspect-logs`). Advance it there with
  `git -C <repo root> merge --ff-only <branch>` when it is clean.
- **Mailbox** `build/qa-kit/mailbox/`: `to-codex.md`, `to-claude.md`,
  `to-user.md`, `status.md`. Append only, ack requests, read before every
  commit. Before editing a file the other agent owns, ask there first.
- A new agent working on rooms takes its own worktree and wine prefix (see
  `build/qa-kit/README.md`), merges into the room branch, and never edits
  another agent's worktree.
- Never `pkill -f` anything: other agents run wine too. Kill by PID
  (`pgrep -f "^./residentevil.exe$"` for the play folder's game).

## 3. What the user wants (non-negotiable)

1. **Look at it the way the player does.** The player walks around objects,
   behind pillars, up to doors, up and down stairs. Reviewing from the
   original camera positions misses almost everything the user finds.
   Render close-ups from behind, below and beside (`room3d_orbit.py`,
   `room3d_render.py`), and walk the room in game (QA plans, section 6).
2. **The original art is the reference for shape and colour.** Before
   building or changing architecture, look at every camera's HD art
   (`build/hd-backgrounds/StageN/RCsrrc.webp`) and the collision overlay
   (`room3d_evidence.py blocks`). The user rejected an "overcomplicated"
   hall full of invented arches and posts: copy what the art shows, simply.
3. **But gameplay space may grow.** The user asked for room to walk behind
   columns to doors; widening (`stretch_x`, `shift_x`) is allowed and wanted
   where the original is too tight for a free camera.
4. **A storey pair is one model.** The 1F and 2F of a two-storey room must
   look identical where they show the same thing (section 4.2).
5. **Doors are objects, not pictures on the wall** (section 4.4).
6. **Don't claim done until it is seen at full size.** Report what is still
   wrong plainly.

## 4. How the pipeline works now (and what bit us)

### 4.1 Static paint (`static_paint = true`)

The runtime used to paint each room from its own fixed cameras' backgrounds
(projection + tiles cut at runtime). Now a room can be painted once, offline:

- every `[[exemplar]]` square is cut from its source room's HD art into the
  material's texture (`cut_static_tiles`, same resampling as the runtime);
  `gain` brightens a square cut from shade, `contrast` calms one whose light
  varies across it (it repeats as bands otherwise);
- static tiles use world box-mapped UVs and a wrapping sampler (MTL
  extension `re1_sampler linear_wrap`, `src/game/Room3D.cpp`);
- doors, rugs, paintings, `art` wall bands, `art` windows and `ceiling_art`
  zones are single pictures rectified from the art (`room3d_door_art.py`);
- `static_gain` lifts the whole room to the art's brightness (rooms read
  for projection have a dim rig: the dining room needed 2.4);
- materials with no square stay procedural but lit the same way; give every
  visible material a square or a `like` (cartoon procedural surfaces are what
  the user calls "fake").

Pitfalls: an exemplar square is in the reading's *original* coordinates (it
points at the art), never stretched. A square must lie on a plain area of the
art: check it with a marked crop before using it (the hall's first stone
square was a curved column and striped everything).

### 4.2 Storey pairs (`base = { reading = ..., y = ... }`)

`ROOM2030` is `ROOM1060` moved down 6800; `ROOM2020` is `ROOM1050` moved down
6500. Everything about both storeys lives in the base reading; upper-storey
parts are `level = 1` zones/items (their walls, floor `floor`, doors) with
`art_room`/`art_dy` when their art comes from the upper room's cameras.
Rules that keep the two builds identical:

- `auto_ceiling = false` in `[shell]` (ceilings raised for one room's
  cameras differ per room);
- every height key must shift with the storey: `_Y_KEYS` plus the special
  cases in `_shift_y` (`frieze_spans`, quad corners). A height that does not
  shift puts geometry a storey off in the other room (we had an 8 m wall
  through the 2F walkway and a ceiling a storey too high);
- check identity after any change: build both rooms and compare faces with
  the y shift removed (see `StaticPaintTests.test_a_storey_builds_exactly_as_its_base`).

Return-visit copies (stage 6/7) are regenerated by
`tools/room3d_sync_returns.py`; a stale copy fails a test.

### 4.3 Widening (`stretch_x`, `shift_x`)

`stretch_x = [[at, delta], ...]` moves everything at or beyond `at` outward;
`shift_x = [[lo, hi, delta], ...]` moves what lies strictly inside a band.
The builder moves the reading's x values; it writes `roomSRRV.layout`; the
runtime (`src/game/ModernLayout.cpp`) applies the same to the loaded
collision records, door/action zones, and arrivals of doors into the room.

- **Entity positions are signed 16-bit**: nothing can stand east of x 32767.
  The hall's east wall could only move 600.
- Check which collision records move (`survey_room3d` + `stretch_function`)
  before building; thresholds go between walls and the nearest things that
  must keep their size (corner piers).
- Door art is painted in the room as the cameras saw it: leaves use the
  un-widened wall line, and occlusion is tested against the un-widened mesh
  (`load_reading(path, stretch=False)`).
- Walk the widened space in game with a QA plan (section 6).
- A door whose art is wider than its original zone (the player stands at
  the visible leaf and nothing answers): `[[action_zone]]` with `slot` (the
  runtime action slot, `[layout] action slot N` in the debug log), `x`, `z`,
  `width`, `depth` in the original room's coordinates. Written to the same
  `.layout` file; the runtime replaces only that slot's zone on its copied
  record (lock, destination and type unchanged) and then widens it like
  any zone. Not inherited through `base`; return copies carry it.

### 4.4 Doors

Every door is now built as a real object (`Builder._real_door`): the shell
wall is cut round its opening (also round doors stacked one above another),
wainscot bands stop at it, the leaf stands 160 behind the wall face, jambs
and head line the reveal, a 170-wide architrave stands 90 proud with a cap,
a threshold covers the recess. `door_art = true` (or per door `art = true`)
textures the leaf from the art. Lessons, in the order they hurt:

1. **`span`/`top` are the LEAF's inner edges** in the art, not the painted
   casing's outer edge and not the collision's door zone. A span too wide
   paints wall, casing and lamps onto the door ("blended wall textures").
   Measure with `tools/room3d_door_probe.py READING --out DIR`.
2. **Doors hidden in the art** (black, edge-on, behind a column or a lamp):
   borrow a lit door of the same kind, `art_from = N` (this room's door N) or
   `art_from = "ROOM1060:5"` (another room's build; build that room first).
   The hall gallery's single panelled door, `ROOM1060:5`, is the mansion's
   standard wooden door.
3. **Partly hidden doors**: a double door is rebuilt from its best-seen leaf
   mirrored into the other; a single door only continues its hidden strip
   (its knob makes it asymmetric: never mirror it). `art_leaf = [u0, u1]`
   names one whole leaf in the camera's view when the automatic choice
   duplicates panels (the blue door); `art_margin` tightens the occluder
   margin for one door.
4. Look at every door texture in a contact sheet and every door in a
   close-up render from the side before installing.

### 4.5 Architecture readings

- Fit to collision blocks and the art together (`room3d_evidence.py
  blocks` draws every block on every camera; measure heights by casting an
  art pixel onto a known plane, see the hall's commits).
- Shared shapes that read well: `[[arcade]]` with `pedestal` (panelled
  pedestals), `frieze_spans` (an arcaded wall, flat or sloped under a stair),
  square piers sized from their blocks, solid stairs (`fill`), turned
  balusters, closed lathe columns.
- Don't invent structure to "support" something: the hall's front arcade
  (arches from the great columns, pilasters in front of doors, posts by the
  stairs) was all invented and all rejected.

### 4.6 Stairs (walkable, Codex's system)

Route hints `room3d/stairs/roomNNNN.stairs`: the last number of a `ramp` is a
**half width** (the runtime allows |side| <= width). Make each ramp span its
flight; 800-900 left a lane down the middle. Navigation is bound to the exact
installed meshes: regenerate after every rebuild of a stair room
(`rebuild_install.sh` does it for the hall).

## 5. The door rollout (next job)

For every room with doors, in walking order (stage 1 rooms first):

1. `door_art = true` in the reading (and in its return copy via sync).
2. `tools/room3d_door_probe.py room3d/readings/ROOMxxxx.toml --out build/qa/doors-xxxx`;
   look at every `doorart.N.png`; set each door's `span`/`top` to its leaf;
   where the art does not show the door usably, `art_from` a lit door of
   its kind; double doors seen in part, check for duplicated panels.
3. Build, and look at a contact sheet of the room's `doorart-*.png` and a
   close-up render of each door from the side (`room3d_render.py` or a
   small poses script; see section 6).
4. `build/qa-kit/rebuild_install.sh ROOMxxxx ROOMyyyy` (rooms that borrow
   come after the room they borrow from), then a QA look plan at the doors.
5. Commit per room or per small batch; merge into the room branch.

Rooms that are not static paint keep their projected walls; door art still
works there (the leaves are `nopaint`/`notile`). Converting a room to static
paint is the larger polish (section 4.1) and needs squares for every visible
material.

## 6. Verifying

- Unit tests: `python -m unittest tests.test_room3d_quality_tools tests.test_room3d_reading`
  (84 at handoff); Codex's 32-bit tests `tests/modern_stairs_test.cpp`,
  `tests/modern_walk_floor_test.cpp` (commands in `docs/MODERN_GAMEPLAY.md`);
  `python3 tests/check_platform_boundary.py`; `python3 tools/build_windows_cross.py`.
- Offline renders: `tools/room3d_render.py BUILT --rdt RDT --eye X Y Z --target X Y Z --out PNG`
  (the runtime's paint, the modern camera's lens; verified against frames).
  Render each changed object from beside and behind.
- In game: a QA plan file (`room S RR`, `via X Z`, `look X Z TX TY TZ DIST PITCH`)
  run through `tools/check_room3d_runtime.run(..., extra_env={"RE1_QA": "1",
  "RE1_QA_PLAN": <windows path>, "WINEPREFIX": <your prefix>})` with a fresh
  output folder; the log's `[qa]` lines say which stops were reached, the
  `l*-v0.ppm` frames show them. `[layout]` lines confirm a widened room.
- Gate: `tools/room3d_gate.py ROOMxxxx --qa-build build/qa-all` (geometry and
  paint audits, the runtime loader check). Soft notes are judgement calls;
  open edges, intrusions and loader failures are not.
- Raw `.ppm` frames are ~1 GB per walk: delete them after review.

## 7. Known open items

- The hall's 2F east doors' borrowed picture has a small offset block at its
  top right; the blue door's head shows a faint seam where the leaves meet.
- Dining room: checker floor procedural (every candidate square had the
  table's shadow); the recess medallion about three quarters from the art;
  some gallery pieces carried open edges over from the old 2F reading.
- Hall: a corner pier's collision (block 7) reaches the moved east wall, so
  the 0.8 m behind it is blocked (outside the corridor).
- The user reported a broken railing on the 2F before the colonnade move;
  not reproduced since.
- ~150 rooms: the door rollout (section 5), then static paint and
  architecture polish room by room, the user reviewing each.
