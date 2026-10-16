# Room3D quality plan: seeing the rooms the way the player does

Status: approved direction, 2026-10-17. Owner: the lead agent. Every agent working
on Room3D rooms follows this document; the per-room workflow in
`build/qa-kit/README.md` is subordinate to it.

## 1. Why the last pass missed what the user found

On 2026-10-16 all 160 rooms were "polished" and the user then walked the main
hall and found, within minutes: railings reduced to black sticks, doors torn
between two cameras' art, pillars that are flat or hollow from behind, arches
floating in the air, loose carpet slices under the stairs, flat green corridor
walls with a ceiling box hanging in space. The reference screenshots are in
`tests/fixtures/room3d-complaints/2026-10-17-hall/`.

Root causes, in order of weight:

1. **We never looked from where the player looks.** The QA walk photographs
   Chris at stops about 2500 units apart, from four follow-camera angles at
   standing height. Nobody rendered a column from behind, a door from 1 metre,
   or the stairs from underneath. The user did.
2. **"Matches the art" was the only test.** Agents compared the follow-camera
   view with the original fixed-camera picture. A pillar that is correct from
   camera 3 and hollow from behind passes that test.
3. **Agents judged from thumbnails.** Review sheets scale each view to
   341x192. Torn door panels and missing back faces are invisible at that size.
4. **The builder's shapes are primitives.** Columns are 8-sided prisms with
   slab capitals, arches are open curved sheets, railings are sticks, newels
   are boxes, stairs have no stringers or underside, doors are flat cards.
   Every room shares these, so every room has the same defects.
5. **One face, many cameras.** Each face takes art from the camera that sees
   it best, so a single door is painted from two or three cameras whose art
   does not line up. That is the "torn" look.
6. **Fallback walls are stretched tiles.** Where no camera saw a surface, a
   patch of art is tiled over it with no regard for scale, giving flat green
   corridors and floating ceiling boxes.

Causes 1 to 3 are a vision problem: agents cannot see defects the tools never
show them. Phase 0 fixes that first, because fixing shapes without it would
reproduce the same blind review.

## 2. Rules for every agent (from now on)

- **Look from everywhere the player can stand.** Front, both sides, behind,
  below (stairs, galleries), and at 1 to 2 metres. If you did not look from
  behind an object, you have not reviewed it.
- **Full size only.** Review PNGs at 1:1 (854x480 frames, or 1:1 crops). Never
  judge from a strip or sheet. At most four views per image you open.
- **Automated checks before eyes.** Run the gate (section 3.7) on every build.
  A room with a failing gate is not reviewable, let alone done.
- **One defect ledger per room,** `room3d/qa/ROOMxxxx.md`: every object, its
  status, and the path of the image that proves it (section 3.6). "Done" is a
  ledger with no open items, not a feeling.
- **The user's screenshots are tests.** Each one is re-rendered from the same
  pose after every fix (section 3.5). A fix is not done until its screenshot
  pose looks right.
- **Finish a room completely before the next.** Unchanged from before.
- **Keep the art.** Fix geometry so the art lands; fall back to tiles only
  where the art truly does not show a surface.

## 3. Phase 0: tools that give agents real vision (about one day)

All tools live in `tools/` of the room branch, with unit tests, and are wired
into `build/qa-kit/` so every worktree uses the same ones.

### 3.1 Object orbit renders (offline, no game needed)

`tools/room3d_orbit.py ROOMxxxx OUTDIR [--object NAME]`

- Reads the built, projected mesh (`qa-*/built/roomxxxx/roomxxxx.obj` with its
  `.proj` and textures) and the reading's object list.
- For every object (every `[[object]]`, `[[door]]`, `[[column]]`, `[[arcade]]`,
  `[[stair]]`, `[[rail]]`, `[[painting]]`, `[[window]]`, `[[sconce]]`,
  `[[chandelier]]`, each `[[zone]]` wall) it renders at 854x480:
  - eight views on a ring at 1.5 m from the object's bounding box, eye height
    1.5 m, looking at the object's centre;
  - one view from below the object's top looking up (stairs, galleries,
    arches, capitals);
  - one view from 4 m, the "approach" view.
- Only poses inside the room and on or above the walkable floor count; poses
  inside a wall are dropped, but a pose from a walkable spot behind the object
  is never dropped (that is the view we were missing).
- Output: `OUTDIR/<object>/view-NN.png` at full size and one 2x5 contact sheet
  per object, plus `index.html` listing every object with its sheet.
- Implementation: the same rasterizer `room3d_projection.preview_obj` uses for
  `preview-cameraN.png`, generalised to an arbitrary camera pose and the
  projected materials. The runtime's tile and fade behaviour must be matched
  (the `.proj` tile lines and `RE1_DUMP_PATCHES=1` dumps are the reference), so
  the offline view shows what the game shows. A mismatch is a bug in this tool.

### 3.2 In-game inspection stops (the game's own renderer)

The QA autopilot gains a `look` line next to `wp` and `via`:

```
look X Z TX TY TZ DIST PITCH   # stand at (X,Z), aim the follow camera at (TX,TY,TZ)
```

- `src/game/QaMode.cpp` walks Chris to `(X, Z)`, then asks `ModernCamera` for
  a fixed boom of length `DIST` and pitch `PITCH` toward the target, holds it
  for the usual settle time, and photographs one frame named
  `qa-sS-rRR-lNN-v0.ppm` (plus the source view with `RE1_QA_SOURCE`).
- `tools/qa_plan.py --inspect` generates the `look` lines from the reading:
  for each object, up to six walkable points on a ring around it (behind
  included), one below any raised part (stairs, galleries), and one
  "face-against-the-wall" point 700 units from each door and painting.
- `qa_playtest.py` writes these frames into a separate `inspect/` sheet set so
  the walk reports stay comparable with the old ones.
- This is the ground truth; 3.1 is the fast approximation. Both are run on
  every room; if they disagree, 3.1 is fixed.

### 3.3 Geometry audit (needs no eyes)

`tools/room3d_audit.py ROOMxxxx` reads the built OBJ and the reading, and
reports per object, with a pass/fail each:

- **Open edges:** edges with one face, grouped per object; a column, newel,
  stair or arch with open edges facing walkable space fails.
- **Single-sided sheets:** faces whose back is visible from any walkable point
  (ray test from the 3.2 inspection points) and have no face behind them.
- **Floating parts:** a part whose bounding box touches no floor, wall,
  ceiling or other part within 50 units (the floating arch slab).
- **Intrusions:** a part that crosses a wall or floor plane by more than its
  own thickness (the pillar standing in a doorway is reported here together
  with the door it blocks).
- **Primitive shapes for round kinds:** `column`, `newel`, `rail` balusters,
  `urn`, `lamp` built with fewer than 16 segments or as boxes.
- **Stair completeness:** a stair without stringers, risers, an underside and
  a newel at each rail end.
- **Door completeness:** a door without casing, recessed leaf and threshold,
  or thinner than 60 units.
- **Coverage:** a walkable point from which more than 10% of the frame is
  procedural fallback or the magenta void.

Output: `OUTDIR/audit.json` and `audit.md` (one table, one row per object).

### 3.4 Paint audit (seams, stretching, repetition)

`tools/room3d_paint_audit.py ROOMxxxx` reads the `.proj` sidecar and the built
textures:

- **Cameras per object:** an object painted by more than one camera fails
  unless the reading declares `split_ok = true` for it with a reason.
- **Seam jump:** along every border between pieces painted by different
  cameras or by a camera and a tile, the mean colour difference of the two
  sides over a 12-pixel band. Reported as a heatmap PNG and a number; a jump
  above 18/255 fails.
- **Texel density:** faces whose projected art is magnified more than 4x at
  the nearest walkable point (the stretched wall look).
- **Repetition:** tiled materials whose tile autocorrelation shows a period
  shorter than 1/3 of the face's visible width from the nearest walkable point
  (the repeating bottle shelf, the kaleidoscope forest).
- **Fallback share:** fraction of the visible surface (from 3.2 points) that is
  procedural rather than art or art-cut tile; above 15% is reported.

### 3.5 Complaint fixtures: the user's screenshots as regression tests

- `tests/fixtures/room3d-complaints/<date>-<room>/NN-<what>.jpg` holds each
  screenshot the user sent, named by the defect.
- `tests/fixtures/room3d-complaints/<date>-<room>/poses.toml` records, for each
  screenshot, the reconstructed player position and camera aim (found with
  `tools/room3d_pose_match.py`, which searches the reading's walkable area and
  camera yaw/pitch for the pose whose 3.1 render best matches the screenshot
  by edge overlap; the agent then confirms it visually at full size).
- `tools/room3d_complaints.py ROOMxxxx` renders every fixture pose with 3.1
  and, in game, with a `look` line (3.2), and writes a before/after sheet:
  user screenshot, current offline render, current in-game frame, side by side
  at 1:1.
- The gate (3.7) fails while any fixture of the room is still marked `open` in
  `poses.toml`; an agent closes one only with the before/after sheet attached
  to the ledger.

### 3.6 Review protocol and the defect ledger

Each room has `room3d/qa/ROOMxxxx.md`, committed with the room:

```
# ROOM1060 main hall - defect ledger
| object | audit | paint | orbit viewed | in-game viewed | status | evidence |
| column.sw1 | pass | pass | 10/10 | 6/6 | open: capital is a slab | qa/1060/column.sw1/view-03.png |
```

- Every object from the reading gets a row; the tools create the rows, the
  agent fills `status` and `evidence`.
- `orbit viewed` and `in-game viewed` count the views the agent opened at full
  size. A row with fewer than all views is not reviewable.
- Status values: `open: <defect>`, `fixed`, `accepted: <reason>` (for a
  real limit, such as art that never shows a surface). Nothing else.
- A room is done when: the gate passes, every row is `fixed` or `accepted`,
  every complaint fixture is closed, and the lead has opened three random
  objects' behind-and-below views and agrees.

### 3.7 The gate

`build/qa-kit/room_gate.py ROOMxxxx` runs 3.1, 3.3, 3.4 and 3.5 on the room's
current build and exits non-zero on any failure, printing the ledger rows that
block. `rebuild_many.py` runs the gate after installing and marks the room
`GATE FAILED` in its output; the lead does not merge a room whose gate fails.
`RE1_ROOM3D_GATE=0` skips it only for tool development.

## 4. Phase 1: builder fixes shared by every room (two to three days)

All in `tools/room3d_reading.py` and `tools/room3d_projection.py`, each with
unit tests and an orbit-render fixture that is checked into
`tests/fixtures/room3d-shapes/`.

1. **One camera per object.** A door, column, painting, window, rail, newel or
   chandelier takes all of its art from one camera: the one that sees the
   largest share of it most squarely. Faces that camera does not see use a
   tile cut from that same camera's art of the object (not from another
   camera). Walls and floors keep per-piece assignment but pieces are merged
   so a wall between two corners is painted by one camera where possible.
2. **Real doors.** Casing with a 60 unit reveal, recessed panelled leaf, head,
   threshold, handle; the leaf is painted from the door's camera and the
   casing from a tile of that art. Double doors are two leaves on one casing.
3. **Turned shapes.** Round columns (24 segments) with fluting as a normal
   map-like texture cut from the art, moulded base and capital with a real
   abacus; balusters as turned profiles (vase shape, 12 segments); newels as
   square posts with cap and base; handrails with a moulded section.
4. **Solid arcades.** Arches with depth equal to their columns, closed soffit
   and back, springing from the capital, with the spandrel wall above filled
   to the beam. No part may be unattached (3.3 floating test).
5. **Solid stairs.** Closed stringers, risers, a continuous runner carpet,
   an underside that reads as panelling, landings, and a rail that ends in a
   newel at both ends. Imperial stairs (main hall) are one assembly, not
   slices.
6. **Walls that were never seen.** Tile from the same wall's nearest painted
   piece at the measured texel scale; the ceiling always at the measured
   height; corridors get the same cornice and skirting as their painted parts.
   No floating ceiling boxes: the 3.3 floating test covers them.
7. **Closed objects.** Every object kind emits back faces and caps; the
   builder's unit test renders every kind from its orbit and asserts no open
   edges.

Default for fidelity (open for the user to change): where the art shows an
object clearly (the hall's columns, balusters and doors), the silhouette
follows the art; where it does not, a clean generic period shape is used, but
it must still be solid, complete and painted with that room's art.

## 5. Phase 2: pilot rooms

1. Main hall 1F and 2F (ROOM1060, ROOM2030) with every complaint fixture.
2. The dining room and its 2F gallery (the room in the first two screenshots:
   the railing, the columns and the stained-glass wall).
3. One corridor with doors (the torn-door screenshots), to prove 4.2 and 4.6.

Each pilot goes through the full Phase 0 loop, then the user walks it. The
user's verdict, with new screenshots as fixtures if needed, gates Phase 3.
Nothing in Phase 3 starts until the hall is accepted.

## 6. Phase 3: every other room

- Rebuild all rooms with the new builder; run the gate on all 160; the gate's
  ledger rows become the work list.
- Order: rooms the player sees first and most (stage 1 entry rooms, the
  corridors, then stage 2, 3, 4, 5); stages 6 and 7 regenerate from 1 and 2.
- Subagents take rooms in their own worktrees exactly as before (one worktree,
  one wine prefix, one QA build dir each; `build/qa-kit/README.md` has the
  table), but now the gate decides what "done" means, and the lead opens the
  behind-and-below views of three objects per room before merging.
- Tool changes stay with the lead: a subagent that needs a builder change
  files it in `room3d/qa/TOOL_REQUESTS.md` instead of editing `tools/`.

## 7. Division of work and coordination

| Who | Owns | Does not touch |
|---|---|---|
| Lead | Phase 0 tools, Phase 1 builder, merges, play folder, gate | room readings while a subagent owns them |
| Room subagents | readings and ledgers of their rooms | `tools/`, other rooms, the play folder |
| Other agent (separate machine) | its stage 3/5 rooms, the modern camera | shared tools without a note in the README |

Everything merges into `room3d/31-portable-overrides` and then `main`
(locally; never pushed without the user). The split table and the state notes
live in `build/qa-kit/README.md`; this document is the plan.

## 8. Definition of done for the whole effort

Every one of the 160 rooms has: a passing gate, a ledger with no open rows,
all complaint fixtures closed, and the user's acceptance for the pilot rooms.
The user can walk any room with the modern camera, stand behind any pillar,
under any stair and against any door, and see solid, complete, art-painted
geometry.
