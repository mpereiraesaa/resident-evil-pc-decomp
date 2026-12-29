# Closed keyhole escutcheon

These four 854×480 diagnostics contain synthetic textures only. They verify
the front opening, rear annulus, side thickness and recessed well; they are
not evidence of room or original-art fidelity.

Regenerate with the Room3D Python environment:

```
python tests/fixtures/room3d-shapes/keyhole/render.py --out tests/fixtures/room3d-shapes/keyhole
python -m unittest tests.test_room3d_keyhole
```

The opt-in reading object uses a measured oval and a reconstructed lock slot:

```toml
[[object]]
kind = "keyhole_plate"
at = [3686, 2760] # XZ at the centre of the front face
y = -8510
wall = "south" # front points into the room: south +Z, north -Z, west +X, east -X
radii = [30, 38]
thickness = 7
hole_radius = 8
hole_y = -6 # relative to plate centre, positive down
stem_half_width = 4
stem_bottom = 16 # relative to plate centre
segments = 64 # 32..256
material = "steel.keyhole"
well_material = "steel.lockshadow" # optional: omit all well controls for a through opening
well_depth = 4.5 # distance behind the front face
well_thickness = 1
```

Paint both materials from the original art. The ellipse and opening are closed
front/back/edge strips with outward winding, including the inside of the slot.
The well is a separate closed solid. Coordinates are rounded in the base-room
frame at three decimal places and checked as float32 before emission.
The opening's bounding rectangle must fit inside the oval; invalid dimensions,
an incomplete well or geometry that collapses on export fail before emission.
Existing object kinds and door defaults do not change.
