# Static art rugs

A static-painted `kind = "rug"` uses one rectified HD picture over its complete
top, including `border`. It accepts the common `art_camera`, `art_exclusive`,
`art_occlusion`, `art_margin`, `art_gain`, `min_density` and `mirror` controls.
An asymmetric runner should set `mirror = false`.

Set `thickness = 16` to close the sides and underside. The top stays12 units
above its level's floor; the underside is `thickness` below the top.
`edge_material` paints those faces, falling back to the rug's `material`.
Give that material an HD exemplar too. Omitted or zero thickness preserves
the legacy flat top; negative or nonfinite thickness fails the build.
