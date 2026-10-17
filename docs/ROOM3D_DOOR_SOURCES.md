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
