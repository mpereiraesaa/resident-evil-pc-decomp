# Plain door casing diagnostic

`frame_cap = false` omits the projecting head cap for doorways whose reference
art shows a plain three-sided casing. The default remains `true`. The leaf,
jambs, head, threshold and architrave remain in both variants.

`frame_head_height` can measure the horizontal head independently from the
jambs' `frame_width`; it defaults to that width. The wide variant uses 300-wide
jambs and a 110-high head with no cap. Existing default variants stay unchanged.

Regenerate the six native 854x480 shape diagnostics from the repository root:

```
python tests/fixtures/room3d-shapes/plain-door/render.py --out tests/fixtures/room3d-shapes/plain-door
```

These deliberately use white material without game assets. They show the
geometry change; they do not establish room fit, texture quality or acceptance.
