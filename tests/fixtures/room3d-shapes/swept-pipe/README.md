# Joined elliptical pipe

Four native854×480 asset-free diagnostics show a curved taper from front,
back, side and below. Their synthetic gold highlight is a geometry/UV aid,
not evidence of any room's original art fidelity.

```
python tests/fixtures/room3d-shapes/swept-pipe/render.py --out tests/fixtures/room3d-shapes/swept-pipe
python -m unittest tests.test_room3d_swept_pipe
```

The new controls are opt-in on an ordinary pipe:

```toml
[[object]]
kind = "pipe"
from = [0, 0, -100]
via = [[0, 0, 0], [20, -30, 80], [120, -20, 100]]
to = [300, 30, 100]
sweep = true
radii = [[25,25], [25,25], [35,22], [25,14], [10,8]]
sweep_up = [0,0,1]
segments = 48
material = "brass.handle"
```

Each radius pair gives the ellipse's two half axes at its path point.
Omitting radii uses the pipe's ordinary radius at every point. sweep_up
chooses the first section's U direction; parallel transport carries the
frame along the path. A reference parallel to the initial path uses a stable
cardinal fallback. Existing from/via/to transforms and storey inheritance
apply; the radii and reference are relative values and do not move.

The joined rings have only two end caps, with no internal discs at bends.
Inputs need2..128 distinct points,16..128 radial segments, positive radii
and closed caps. Reversals, local folded faces, invalid numbers and geometry
that collapses after decimal/float32 export fail before mesh emission.
Points are rounded in the base room at three decimal places. Pipes without
sweep retain their previous geometry and caps.
