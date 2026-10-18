# Independent static UV periods

Run `python tests/fixtures/room3d-shapes/rectangular-uv/render.py --out tests/fixtures/room3d-shapes/rectangular-uv`.

Four native854x480 views show identical closed geometry and the same synthetic
calibration texture. The half-tile represents a180x1200 strip: its two columns
are90 world units wide and its twelve rows are100 world units high. The square
case compresses the vertical scale and repeats the long donor. The rectangular
case uses the actual Builder/Palette controls to retain that strip's proportions.
This diagnostic is not original game art or room acceptance.

A static exemplar with `uv_origin` and `uv_axes` can set
`uv_period = [360, 2400]`. These are the full mirrored texture periods, measured
along the selected U and V world axes. Both must be finite positive numbers.
The source cut still comes from `at`, `a`, `b` and the original camera. `side`
still controls the existing tile registration. With no `uv_period`, the UV frame
keeps its previous `[2 * side, 2 * side]` periods and output is unchanged.

The frame anchor follows widening and storey inheritance; periods stay lengths.
An exemplar that uses `like` inherits its source's periods, like the other source
controls. Do not put a period override on the alias: define its own camera and
UV frame for a distinct scale. All these controls require `static_paint = true`.
