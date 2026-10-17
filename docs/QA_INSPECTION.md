# In-game Room3D inspection

`RE1_QA_PLAN` accepts the existing `room`, `wp`, and `via` lines plus:

```
look X Z TX TY TZ DIST PITCH
```

Chris walks to `(X,Z)` (within 80 units), settles, and captures a single modern
view aimed at `(TX,TY,TZ)`. `DIST` is the desired boom length in room units;
`PITCH` is radians, positive downward in negative-Y-up coordinates. The boom
keeps its bearing; the shell may shorten it and the usual shoulder offset.
The actual camera eye and target are logged when the frame is requested.
Blocked inspection stops are reported and skipped without teleporting Chris.

Walk and inspection stop indices are independent. Walks retain their two
passes and `wNN` filenames. Inspection runs afterward with `lNN-v0.ppm` and,
with `RE1_QA_SOURCE`, `lNN-vs0.ppm`. Put inspection lines after the walk lines;
`via` belongs to the most recent `wp` or `look` section. A plan containing only
look stops goes directly to inspection.

Generate a walk plus inspection with `tools/qa_plan.py --inspect` and its
normal arguments. `--reading` overrides the inferred reading path. Inspection
uses the builder to measure each reading entry, including inherited entries,
compound objects, individual arcade pillars, and exposed zone walls. It
samples up to six walkable ring points, a point below raised geometry where
walkable, and a point 700 units inside each door/painting. Unavailable objects
remain explicit in the generated inspection manifest.

`tools/qa_playtest.py --inspect` appends that pass; `--inspect-only` runs only
inspection. `--readings` selects another reading directory. The normal walk
reports/sheets keep their format. Each room's `inspect/` contains native-size
PNG frames, a report of reached/blocked/missing views and actual cameras, an
HTML index, and native-size photo/source pairs. Raw PPMs move into
`inspect/frames/`; delete them after review, retaining PNGs. Analysis can be
repeated after raw-frame cleanup.

`tools/room3d_complaints.py ALL --ingame --prefix 2 --out build/qa/i-fixtures`
renders the fixture poses. `--fixtures`, `--built`, `--mods`, `--exe`,
`--extra-mod`, and `--assets` select inputs. `--offline DIR` inserts the lead's
`IMAGE_STEM.png` render between the reference and game frame. Comparison
images retain every source pixel without resizing. Missing poses, captures,
or incomplete sessions fail the run. Use a fresh output directory for each
pose revision; `--analyze-only` accepts only the same captured plan.

The shared inline `pose` table contains `room`, `player = [X,Z]`,
`target = [TX,TY,TZ]`, `distance`, `pitch`, and the recorded `eye = [X,Y,Z]`.
The renderer does not change fixture statuses. Pose edits preserve every
non-pose assignment and comment.

Validation:

```
python -m unittest tests.test_qa_inspect tests.test_room3d_complaints
mkdir -p build
g++ -m32 -std=c++17 -O2 -ffunction-sections -fdata-sections -Isrc \
  tests/qa_look_test.cpp -Wl,--gc-sections -o build/qa-look-test
./build/qa-look-test
python3 tests/check_platform_boundary.py
python3 tools/build_windows_cross.py
```

Fixture tours use the normal 600-unit route clearance and return through the
first fixture position between close-ups. This avoids connecting independent
poses through the rear staircase merely because its footprint has floor below
it. These route changes apply only to the complaint runner.

Phase 0 evidence is retained outside the worktree at `build/qa/i-1060-final`
(201 reached/captured of 235 planned, with 60 native frames reviewed in
`review/`) and `build/qa/i-fixtures-reviewed` (14/14 reached and captured;
`sheets/`, `report.json`, and measured camera positions in the pose fields).
The complaint screenshots were cropped; their original viewport and FOV are
unknown. The poses reproduce the reported surfaces without cropping or scaling
the native game evidence. Avatar heading and the outer framing can differ.
The original-art dining reference uses the QA player, Chris.

The merged offline renderer applies the runtime's 16:9 presentation crop
at focal 220. Recorded eyes let its geometry align with the game capture.
The in-game runner also publishes `IMAGE_STEM-ingame.png` in the output root;
the preserved offline CLI and `render_fixtures(folder, built_root, out, room)`
include these in their native-size `IMAGE_STEM-before-after.png` sheets.
`--offline DIR` accepts either `IMAGE_STEM.png` or `IMAGE_STEM-offline.png`.
The evidence meshes are the pinned pre-Phase-1 `qa-all` snapshot, retaining
the reported defects independently of later builder fixes on main.
