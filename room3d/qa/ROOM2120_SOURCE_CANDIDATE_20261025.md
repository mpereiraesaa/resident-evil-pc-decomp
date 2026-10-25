# ROOM2120 / ROOM7120 terrace source candidate

Private branch: `room3d/codex-2120-material`. No main merge or play-folder install.

Source review: all five Stage 2 HD backgrounds (`RC2120`–`RC2124`). The
roofed deck has dark timber boards and soffit, weathered pale walls, a wood
door, a fluted white post covered in hanging ivy, a white vine-covered
balustrade, and a wooded night horizon. The east walkway has an arched
window, blood on the wall and deck, and a pale garden below.

This small reading pass enables a source-art leaf for the clear door in
camera 0 and adds three physical ivy trails on the post and near rail. The
existing forest/projection setup is retained; a whole-room static paint
conversion would reduce the forest to a repeated flat material.

One paired offline pass: both exports have 17,982 triangles, 37,398 vertices
and 29 audited objects. The door leaf has 100% source-art coverage. The
projection assigned 1,149 of 13,207 pieces (7%) in each copy. Both no-render
gates have the same 87 blockers, including these hard findings in parts that
predate this candidate:

- `object.0` and `object.2` (balustrades): each crosses a wall plane by 130
  room units; the audit limit is 120.
- `object.4` (round table): paint-seam colour jump of 38/255 in orbit view 7.
- `window.0` (arched window): four open edges, example at
  `[24854, -2300, 20225]`.

The added ivy objects `object.6`–`object.8` have no hard findings. Both TOML
readings load, return sync is clean, twelve botanical tests pass, and the
platform-boundary and `git diff --check` checks pass.

Open gates: correct the four hard findings, then run source/orbit views to
check ivy depth/density and the door, native Chris/Jill traversal, lighting,
performance, and eventual main merge/preview companions. The overturned
wicker chair, blood, scalloped roof edge, railing detail and distant forest
have not been rebuilt or signed off. This private candidate is held; it is
not a room sign-off or an installed room.
