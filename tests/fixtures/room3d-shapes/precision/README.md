# Closed geometry diagnostics

The six 854x480 PNGs are native-size geometry review fixtures for measured
closed panelled leaves and sub-unit globe export. The globe uses the gallery
plate's radius 15, XYZ scales 0.2/8.33/1 and 24x48 tessellation. The leaf has two
fields recessed 25 units, front/back bevels and a closed perimeter 80 units deep.

Reproduce from the repository root with the Room3D Python environment:

```sh
python tests/fixtures/room3d-shapes/precision/render.py --out build/precision-views
```

The renderer uses diagnostic illumination and a white material, with magenta
outside the model. No game assets are required. These images test shape and
closed backs/edges; they do not represent game art or room acceptance.
`tests/test_room3d_globe_precision.py` checks all eight measured hardware shapes
after the runtime's float32 coordinate parse, default output and storey identity.
`tests/test_room3d_door_leaf.py` checks leaf topology and actual field-depth rays.
