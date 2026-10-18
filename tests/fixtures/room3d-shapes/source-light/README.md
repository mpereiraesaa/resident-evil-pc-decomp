# Measured source illumination after a panel repair

Run `python tests/fixtures/room3d-shapes/source-light/render.py --out tests/fixtures/room3d-shapes/source-light`.

The four native 854x480 views compare identical closed door geometry and
reconstructed diagnostic grain before and after `art_preserve_light` restores
the source's broad shadow. The lower detail stays visible at the positive gain
floor. These synthetic textures isolate the feature; they are not game art.

The opt-in `[blur_radius, minimum_gain, maximum_gain]` uses atlas pixels and
requires a fully observed rectified source. Existing readings omit it and keep
their previous output. File-only donors must use a rectified donor specification
to request source-light preservation. Geometry, UVs and colour ratios are unchanged.
