# Shared room detail helpers

`tools/room3d_details.py` supplies opt-in geometry builders. It does not alter
existing readings, emit canvas art, select material textures or add lights.
Place and size each object against its room's HD art before adopting it.

## Rectangular picture moulding

```python
from room3d_details import emit_picture_frame

emit_picture_frame(mesh, side, line, a, b, top, bottom, use("brass"),
                   width=110, depth=110, canvas_depth=70)
```

`a..b` and `top..bottom` describe the canvas aperture. `line` is the wall
plane; `side` is `south`, `north`, `west` or `east`, with the same inward
directions as the room builder. The canvas stays on its existing plane,
usually 70 units into the room. Emit its art separately, without moving its
UV frame or expanding it to cover the moulding.

The frame has four mitered sides, a closed back, inner rebate and outer edge.
No face crosses the canvas aperture. The default profile has a recessed inner
groove and a raised outer bead. An optional `profile` replaces it with 2–64
`[offset, projection]` pairs, normalized to `width` and `depth`. Offsets must
increase from 0 to 1; projections must lie in (0, 1]. The first projection
must reach at least `canvas_depth`, so the canvas cannot float ahead of its
rebate. Profiles are caller-supplied measurements, not inferred ornaments.

Long bars share lighting-cell subdivisions across their front, back and
edge faces, so miter joins do not introduce T-junctions. All four wall
orientations have outward winding. Oval and leaning canvases are not supported
by this rectangular helper; retain their existing builders.

## Twin frosted-globe wall lamp

```python
from room3d_details import emit_twin_globe_lamp

emit_twin_globe_lamp(mesh, wall_point, out_dir, use,
                     glass="glow", metal="brass", scale=1.0)
```

`wall_point` is the centre of the brass backplate on the wall. `out_dir` is
the unit XZ normal into the room, for example `(0, 1)` for a south wall.
`use` is the builder's palette hook; its returned material must be registered
on the mesh. Use the room's painted brass and opal material, with an appropriate
emissive setting for lit glass. The helper does not change the lighting rig.

At scale 1, the two globes have radius 110, centres 270 units to either side
and 270 units in front of the wall, 228 units above the backplate centre.
Uniform `scale` changes the complete fixture. The backplate's rear sits
exactly on the wall; curved brass arms run into the collars under the globes.
Each arm is a single closed sweep, with no overlapping capped elbow segments.
The turned backplate, arms, cups and globes are closed solids; assembly joints
overlap locally to avoid visible gaps. All sides and undersides are emitted.

## Everyday props, statues and rock

- `tools/room3d_props.py` holds the one good model of each kind of plain
  thing: crate, carton, chair, table, toilet, basin, bookshelf. Improve that
  model instead of adding a variant.
- `tools/room3d_blend.py` melts simple volumes into one closed skin; the
  statues of the art room are made with it (`tools/sculpt_marbles.py`).
- `[relief]` cuts rock out of flat walls (`tools/room3d_relief.py`): `ribs`
  for broken rock with ledges, `rubble` for loose stones along the walls. Its
  pictures come from `tools/make_cave_rock.py`.

## Export and validation

Both helpers round in `mesh.phase`'s shared base frame to three decimal places,
then restore the caller's vertex precision. Base/storey builds retain the same
geometry and UVs after their Y translation. Invalid dimensions, collapsed
float32 faces or missing materials fail before any geometry is written.

Run `python -m unittest tests.test_room3d_details`. The tests check winding,
watertight edges, all wall directions, measured frame relief, an empty canvas
aperture, lamp wall attachment and cup support, storey geometry/UV identity,
uniform scale and rejection without partial output.

Initial engineering fixtures were reviewed at 1280×960 from front, side,
below and rear in `build/qa/details-codex-v1`. Their solid-colour diagnostic
materials are not room textures. This proves the generic shapes can be drawn;
room-specific fit, painted materials, contact/clearance checks and native
gameplay review remain required after integration.
