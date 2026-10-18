# Sampling a door from another room's original HD art

`art_from = { room = "ROOM1180", door = 0 }` samples the original HD picture
at that reading's door 0. It uses the donor's leaf measurements, cameras and
unwidened occluders, while keeping the target door's model and opening.
This is useful when the other side of the same door is visible in another room.

Optional `span`, `top` and `bottom` fields fit the source leaf without changing
its reading, for example:

```toml
art_from = { room = "ROOM1180", door = 0, span = [5750, 6800], top = -3160 }
```

Measure these in the donor's coordinates with the door probe. They apply to
the source picture only; the target's `span` and `top` still define its model.

The donor reading and RDT are read only. No donor build, installation or texture
file is required, and the source frame stays fixed when the target inherits a
storey offset. It samples the named door's original picture, ignoring any
`art_from` chain in the donor reading. Check the extracted texture: a source
that is hidden, badly measured or dark remains unsuitable.

The existing integer and `"ROOM1060:5"` forms still copy an already-built
door texture and require that donor to be built first.

A door or flat picture may set `art_gain = 2.0` to expose its HD pixels after
rectification and lower-panel reconstruction. The default is1. A borrowed
built texture receives the target's gain after copying; a directly sampled
counterpart receives it after sampling. Values must be finite and positive.
This changes exposure, not missing geometry or missing picture content.
`art_camera`, `art_exclusive` and `art_occlusion` also reach door leaves;
exclusive camera selection prevents a different view supplying a foreign
wall patch. Inspect the resulting full-size leaf before accepting it.

`art_depth` places the sampling plane relative to the unwidened wall, positive
toward the room. The default140 preserves existing pictures. A door measured
at its actual recessed leaf may use `art_depth = -160`; this matters in grazing
views where sampling in front of the wall would pick up the casing instead.
The finite signed distance affects sampling only, and stays the same when a
storey is inherited. The door's model and opening still use `span`/`top`.

`leaf_recess` sets the physical leaf's distance behind the wall (default160).
Its jambs, head reveal and threshold follow that depth; the architrave stays
fixed. For example, `leaf_recess = 30` puts a leaf120 behind the default
90-proud casing. Fit both the casing and leaf in a grazing view: changing
the span to compensate for an incorrect setback moves the casing too.
The value must be finite and positive, and does not shift between storeys.
It is independent of `art_depth`, which only locates the sampling plane.

For measured panel relief, a door with `door_art = true` may set:

```toml
leaf_thickness = 80
leaf_panels = [
  { outer = [0.10, 0.10, 0.40, 0.40], inner = [0.15, 0.15, 0.35, 0.35], depth = 25 },
]
```

Measure `outer` at the moulding's outer edge and `inner` at the recessed
field's edge in the final rectified leaf. Both use normalized top-left
picture coordinates. The model bevels between them, recesses the field by
`depth` (default25 world units), and repeats the relief on the back. Its
closed perimeter samples the corresponding stile/rail grain across the
thickness. `leaf_recess` still locates the front surface; `leaf_thickness`
extends behind it (default80 when panels are supplied). An empty panel list
with explicit thickness builds a closed flat leaf. Existing doors without
either field keep their previous geometry.

Panels must not overlap or touch. Their fields, bevels, stiles and separate
cut boundaries need at least2 world units, and the two recessed fields must
leave at least2 units of solid wood between them. Dimensions must be finite;
thickness must be smaller than both the leaf width and height. The builder
rejects invalid measurements. Recheck any hardware's seating after adding
relief, and inspect the actual front, back, edges and underside at full size.

A small `[[object]] kind = "globe"` can use `precision = 3` to retain
sub-unit coordinates in its OBJ. The default 0 keeps existing integer output;
allowed values are integers 0..3. Use this for thin hardware whose dense rings
would otherwise collapse after rounding, and check the exported topology at
float32 precision, as the game reads it. It does not add segments or change
other objects. Coordinates are rounded in the shared base frame, so storey
copies retain the same shape. The diagnostic views in
`tests/fixtures/room3d-shapes/precision/` show a thin globe and a closed
panelled leaf without depending on any game assets.
The projection pass retains the original XYZ text for unchanged source
corners, including these sub-unit coordinates. Newly interpolated split
vertices keep their existing formatter; an unpainted precise object is not
rounded again merely because it passed through projection.

Every closed door carries its `door_N` shell group, so the modern camera and
body sweep see the leaf and casing. A custom `group` remains an additional
alias for fixed-camera hide rules; visibility metadata does not turn a door
into a non-colliding prop.

`frame_width` fits the visible architrave's width around the leaf (default170).
Measure it separately from the leaf; `frame_depth` is its projection from the
wall. A narrower measured frame can fit a door beside a corner without trim
protruding past the floor/wall junction. Width must be finite and positive.

`art_repairs` restores explicit regions using visible pixels from the same
rectified leaf, after lower-panel reconstruction and before exposure:

```toml
art_repairs = [{ source = [0.43, 0.31, 0.70, 0.68], target = [0.72, 0.31, 1.0, 0.68] }]
```

Each rectangle is `[left, top, right, bottom]`, normalized to the picture's
width/height. Repairs run in order; each source is copied before its target
is written, then resized if necessary. A source containing unknown pixels
fails instead of copying procedural fallback. Use this to remove photographed
hardware after modelling it separately, or restore an identical hidden panel
from its lit counterpart. Measure and inspect both regions. Rectified direct
`art_from = { room = ..., door = ... }` sources support repairs; copying an
already-built donor with repairs is rejected because its visibility mask is
unavailable. A repaired donor can still be copied normally by another door.
Optional `feather` blends the patch edge over a fraction of its shorter side
(`0 <= feather < 0.5`, default0). Pad the target beyond the defect so its entire
interior is replaced. Unknown destination pixels always take the source fully.
Edges touching the picture border take the replacement fully as well.
Optional `match_light = true` scales the copied wood's exposure to the median
luminance of known pixels around the target boundary. It preserves hue/grain
and ignores the central defect when estimating light. Exposure is clamped to
0.25..4; too few known boundary pixels or a dark boundary fails explicitly.
