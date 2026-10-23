# Scoped room-object geometry override — private component

Implemented in `RoomObjectMeshSource.{h,cpp}`, `RoomInit.cpp` and
`TmdAnimation.cpp`. This is an opt-in geometry component, not tiger-room sign-off.
No replacement asset is supplied or bound; rejected tiger V2 remains unused.

Set `RE1_ROOM_OBJECT_MESH_DIR` to an existing directory to enable raw source
registration. With the variable absent/empty, no RDT hashing, parsing or room
replacement file I/O occurs. The original USA path, original live matrices,
animation, eye/pickup records, item flags, scripts and scheduler remain in use.
The separate EMD directory and its refinement/delta behaviour remain unchanged.

## Exact source and lifetime scope

Before any room teardown can yield, and before every RDT load attempt, existing
room tickets expire. `LoadFile` returns the actual raw file byte count only after
a complete read; failure returns `(size_t)-1`. Registration happens before RDT
pointer/texture relocation. It validates bounded relative TMD descriptors,
vertex/normal/primitive extents and TIM block dimensions/byte lengths, then hashes
the entire raw RDT with SHA-256. Unsupported/malformed optional registration
retains the original runtime path; it does not repair the original loader.

The filename key contains zero-based logical stage, actual file stage, room,
actor-file variant, original object slot, TMD part, original TMD/TIM offsets and
full raw-file SHA-256. Example for original stage 1 / room 0x0D / variant 0:

```
s00_f00_r0d_v0_o00_p00_t00004444_i000291f4_6029a516667d582d44c3908093235fb558ba8c0fb12c58873fe5ab6d51cb1cfe.r1mesh
```

The stage-6 return uses `s05_f05`; actor variant 1 uses `v1`, even when the two
raw actor files happen to match. Full-file identity includes the scripts and
texture bytes; no address-only or filename-only source lookup is accepted.
Filenames are generated from bounded numeric fields and a hex digest. The
existing R1MESH01 header's authoring hash remains informational, as in the EMD
format; source selection uses this exact raw identity rather than x87-dependent
converted float hashes. A renamed mesh is an explicit author-provided override,
not a cryptographically authenticated asset.

Eligibility additionally requires the actual room-object record and its bound
TMD part. Animation creation assigns a generation/serial ticket; the async
request captures that ticket before yielding. Resolve requires the same live
animation address, source part, generation and serial. Rebinding a record or
animation expires earlier tickets. Reload at identical arena addresses cannot
reuse an earlier ticket; failed loads also invalidate. Generation exhaustion
disables registration rather than wrapping. Special complex-object creation
invalidates any prior animation binding and does not enter this route.

A current room ticket suppresses the existing EMD range lookup: that registry
only invalidates overlapping EMD loads, so an old EMD range could otherwise
match a later RDT arena. This check allocates no memory and still suppresses
entity refinement when key allocation fails. Missing/invalid room files retain
the freshly stored original geometry, not a refined EMD approximation.

## Transaction and format

The RDT route calls the same R1MESH01 replacement transaction as the EMD route.
All elements, finite 11-float vertices, 16-bit index bounds, aggregate caps and
exact EOF are validated before replacement; every new viewport buffer is
allocated before old buffers are released. File handles and temporary buffers
unwind on allocation failure. Existing material/texture fields remain intact.
No RDT subdivision, entity delta, new animation clock or world-space baking is
introduced. No synchronous 4K texture decode is performed.

Important correction to the earlier route proposal: the tiger has one source
primitive/material kind, but `PSXObject_Resize` produces **four** viewport
elements. Actual source counts are 233 / 233 / 234 / 234 triangles and
699 / 699 / 702 / 702 vertices. A replacement must preserve this actual
post-Store element count and its material identities; a one-element file is
rejected. Authored tiger/cabinet/trim NPZ groups do not become render materials
automatically. Their source-atlas UV assignment or a separately implemented
scoped material/draw-group route remains necessary.

## CPU/build evidence and remaining gates

`python3 -m unittest tests.test_room_object_mesh_runtime tests.test_room10d0_tiger`
passes 6 checks in 16.606 s on a real 32-bit Linux ABI. Checks include SHA-256
known vectors, exact independent Python hashes for all four original tiger and
return actor RDTs, stage/variant/slot separation, failed-load and same-address
reuse, record/animation rebinding, malformed source bounds/TIM dimensions, and
injected registration/key/binding allocation failures.

The actual shared R1MESH01 function is tested with malformed header/count,
NaN/index/tail/overflow cases, injected first/second-element vector allocation
failure and second viewport allocation failure. Failures retain both original
elements. Success retains original material fields. A separate harness uses
the actual `PSXObject_Store`, real Marni CPU viewport buffers and actual override
helper for all four shipped RDTs: all 934 triangles round-trip bit-for-bit in
position/normal/colour/UV/index buffers and all five material/texture fields.
It deliberately overlaps a stale EMD range with refinement enabled and verifies
the valid room ticket prevents any refinement when no override file exists.

Fresh private Windows build: all 115 project translation units compile/link,
followed by dependency-aware rebuilds after final source changes. Existing
FFmpeg prefix is shared by symlink; root objects/executable are untouched.
PE SHA-256: `a474f6c98d1bbcbbd5a6ad7d0092390c7f84cf306cff0a48439c971ac77babeb`.
Platform boundary and whitespace checks pass. No game, hardware GL/D3D or GPU
job was run. Existing FFmpeg/D3D library `.drectve` linker warnings remain.

Still held: accepted V3 geometry with source reward openings/eye visibility,
authored material/UV binding, actual original and return puzzle states for both
actors, GPU/native visual and live matrix review, loading/memory/pacing gates.
Modern camera/aim obstruction still queries the static Room3D grid; adding a
posed dynamic room-object ray query is separate required work. This component
does not claim to implement it or complete DoD 11.
