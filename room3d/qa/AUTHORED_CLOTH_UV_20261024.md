# Opt-in per-corner library mesh UVs

A library mesh reading can select `authored_uv_groups = ["blanket"]`.
Its NPZ supplies numeric, finite `face_uv[face, corner, uv]` coordinates,
with shape `(len(faces), 3, 2)` and absolute values at most 65536.
These coordinates are authored texture repeats, independent of placement.
Groups not selected retain their existing mapping. Selected coordinates
bypass both leaf and static world-box mapping and follow face winding
through the Y reflection and any emit reversal.

The existing `load_asset` tuple API is unchanged. Without opt-in, the
extra array is ignored. Invalid requests, missing charts, malformed arrays
and excessive expanded storage are rejected before any asset mesh emission.
The existing 32 MiB expanded archive bound still applies.

`tests.test_room3d_authored_uv` verifies pre-change canonical OBJ byte
identity using a recorded synthetic fixture hash, exact group selection,
reflection and flip pairing, world/leaf override, and transactional failure.
The fixture has no dependency on the private asset library.

Actual keeper bedding V2 is opted in privately in ROOM10E0 and ROOM60E0.
The object-only export check verifies all 5672 blanket triangles and 13290
shared-corner comparisons per variant against the delivered face charts.
Geometry, material assignments and non-UV OBJ records remain unchanged.
The separate sewn edge intentionally has its own chart. Coordinates retain
the OBJ writer's existing four-decimal precision (maximum error <0.00005).
This proves authoring integration, not final linen materials, room gate,
in-game appearance, mirror rendering or whole-room completion.
