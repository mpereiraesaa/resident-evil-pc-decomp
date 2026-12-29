# Profiled door casing

Four native 854×480 asset-free diagnostics show the front opening, back,
mitered corner relief and closed foot ends. The directional grain is synthetic
and is not evidence of any room's art fidelity.

Regenerate with the Room3D Python environment:

```
python tests/fixtures/room3d-shapes/door-frame/render.py --out tests/fixtures/room3d-shapes/door-frame
python -m unittest tests.test_room3d_door_frame_profile tests.test_room3d_door_frames
```

The optional door controls are:

```toml
[[door]]
wall = "south"
span = [2250, 3725]
top = -3450
frame_width = 120
frame_head_height = 120 # defaults to frame_width
frame_depth = 30
frame_cap = false # required with frame_profile
# [fraction outward from the opening, fraction of frame_depth]
frame_profile = [[0, 0.35], [0.12, 0.4], [0.24, 1], [0.43, 0.9], [0.58, 0.5], [0.78, 0.55], [1, 0.25]]
frame_jamb = "wood.casing.vertical" # optional; defaults to frame
frame_head = "wood.casing.horizontal" # optional; defaults to frame
```

Offsets must increase strictly from 0 to 1. Depths must be positive and no
greater than 1; there must be 2 to 64 pairs. Measure each room's section from
its own art rather than treating this diagnostic section as a mansion default.

The trim forms one closed three-sided solid. Miter edges join the head to the
jambs; separate materials support the original grain direction on each piece.
Front and back bands, inner and outer boundaries, and both foot ends are
closed and face outward. Positions are rounded in the base-room frame at three
decimal places and checked at float32 precision before emission. Collapsed or
invalid profiles fail before writing the frame. The leaf, reveal and threshold
keep their previous geometry. Omitting the profile preserves legacy output.

Long bars are subdivided at the mesh's lighting-cell size. Front, back and
boundary subdivisions agree, so lighting interpolation cannot span a whole
jamb while the profile and its closed miters remain continuous.
