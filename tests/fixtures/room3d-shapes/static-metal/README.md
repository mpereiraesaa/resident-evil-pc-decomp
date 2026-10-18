# Static metal source highlights and continuous UVs

Run `python tests/fixtures/room3d-shapes/static-metal/render.py --out tests/fixtures/room3d-shapes/static-metal`.

Four native 854x480 front/side views compare identical closed hardware geometry.
The synthetic source isolates the extraction and UV controls; it is not game art.
The retained case keeps the source highlight and maps it continuously across
the plate, spindle and grip without changing axes with each face normal.

Static exemplars can use `flatten_light = false` to retain photographed light.
The default `true` keeps the existing flattened extraction and mirrored repeat.
Use `uv_origin = [X,Y,Z]` and `uv_axes = "xy"` together for a continuous material
frame with a `2 * side` repeat. Any two distinct XYZ axes are supported. The frame
anchor moves with widening and storey inheritance; source crop corners retain
their art coordinates. Both controls require `static_paint = true`.

Omitting the controls keeps the previous extraction, geometry, vertex colours,
UVs and lighting. A UV frame changes only UVs; it does not make metal emissive.
