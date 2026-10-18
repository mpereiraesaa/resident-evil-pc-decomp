# Rectangular keyhole plate

Four 854×480 diagnostics show the front and back of a through opening and a
recessed well from beside and below. Textures are synthetic diagnostic colours;
these images do not establish original-art fidelity or room acceptance.

Regenerate with the Room3D Python environment:

```
python tests/fixtures/room3d-shapes/rectangular-keyhole/render.py --out tests/fixtures/room3d-shapes/rectangular-keyhole
python -m unittest tests.test_room3d_keyhole
```

Set `outline = "rectangle"` on a `kind = "keyhole_plate"` object. `radii`
then gives the horizontal and vertical half-extents of its outer rectangle;
the four exact corners are retained, including when uniform sampling would
miss them. Other controls have the same meaning as the existing
[elliptical plate](../keyhole/README.md). Omitting `outline` or setting it to
`"ellipse"` retains the original geometry, UVs and colours byte for byte.

The rectangle, circular head and narrow stem are closed front/back/edge
strips, including the inside of the opening. The optional well is a separate
closed solid behind it. The opening must leave metal on every side; invalid
dimensions and collapsed float32 faces fail before any geometry is emitted.
Source room readings must measure the plate and opening from their art and
paint both materials from it. The dimensions here exercise the emitter only.
