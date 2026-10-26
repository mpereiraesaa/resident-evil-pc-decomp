# ROOM2120 / ROOM7120 4K material checkpoint

This records the passing hard gate at `2d725ced`. A newer private source
candidate adds the east-wall floor pigment, a branching potted sapling and
denser oval-leaf ivy. That newer mesh has not yet completed a paired gate or
full-size source review, and the counts below describe the checkpoint mesh.

Private branch: `room3d/codex-2120-material`. No main merge or play-folder
install. This follows the source and hard-gate receipts; it is not a full
room sign-off.

Both readings now use `static_paint = true`. Every material actually drawn
on a repeating surface has a library map: cool streaked plaster; joined
dark deck boards and soffit; mahogany trim; a separately mapped light oak
round table; pale weathered balustrade; mossy garden; ivy; and the night
treeline. The maps are 4096 x 4096 except the library treeline (2048 x
4096) and clay/rust (4096 x 3586). None of the drawn repeating surfaces
uses the old 512-pixel procedural fallback. The door, pointed window, and
wall blood mark retain one-off HD source cuts, each with 100% reported art
coverage. Their 512-pixel source leaves are separate from the repeating
material system.

The window was moved from room Z 20000 to 19300 after reprojection against
source camera 4; its projected bounds match the visible pointed outline.
The wall blood cutout likewise maps to the red smear in cameras 2 and 4.
Focused side orbits first exposed a pale source-wall halo outside the red
pigment. A 22-point silhouette derived from the rectified source now tracks
the pigment itself; follow-up side views no longer show the halo. The generic
square chair also failed the camera-0 source comparison. It now has a round
seat, splayed legs, a low ring brace, and a narrow three-cane curved back;
its frame remains dark wood while the back uses the pale weathered finish.
The distant forest has one continuous room-space UV frame: the source
camera 2 view now shows dark blue sky above the treeline with no vertical
repeat. The legacy `preview-camera*.png` renderer clamps UVs and showed
false horizontal stripes; source review used `room3d_render.py`, whose
wrapping and mipmaps match the modern renderer.

The full paired material exports each produced 17,447 triangles, 36,289
vertices and 30 audited objects. All 14 material/source-art PNGs in the
two exports were byte-identical. A final mesh-only paired refresh applied
the forest UV, blood outline and chair mesh while reusing unchanged 4K
material maps and re-rectifying the three source-art leaves. The current
pair each has 21,939 triangles and 45,673 vertices; source-art coverage is
100% for all three leaves. The paired OBJ geometry/UV/material arrays and
all 14 maps are byte-identical (the MTLs differ only in their room-name
comment). Both current no-render gates have **zero geometry or paint
failures** and **60 blockers each**, all unsigned status or unreviewed
orbit-view rows. Thus full room acceptance remains open.

The wrapped source-camera review (0, 2 and 4) confirms the window, stain,
and broad material colour families. The exterior east plaster remains
roughly 1.7–2 times darker than the HD source while the covered deck is
already at or above its source brightness; a global gain change would
damage that contrast. The localized lighting correction belongs to the
lighting pass. The distant forest still uses a library treeline rather than
the exact source silhouettes. Floor blood, dense rail ivy, scalloped roof
edge and the overturned wicker chair remain source-detail work. The
standing chair's source-camera framing and pale back need a final native view.

Required before publication: full-size orbit and in-game source review,
Chris/Jill native traversal and story checks, lighting, performance, the
rest of the 12 goal checks, then main merge and preview companion. The
private build/gate/source-view scratch remains temporary while targeted
orbit review is in progress; it must be cleaned at the next handoff.

## Later private source refresh (2ba5d33b)

A bounded mesh-only rebuild after the floor, sapling, ivy and exposed roof
fascia edits produced **28,386 triangles and 63,510 vertices in each room**.
The paired geometry, camera and lighting sidecars agree; all 15 material and
source-art PNGs remain byte-identical between ROOM2120 and ROOM7120, with 11
matching preview companions. No material map or MTL was regenerated.

At full 1280×960 size, source camera 4 now shows a continuous dark timber
fascia where the prior roof slab had a thin open black gap. This is a geometry
fix, not source acceptance: the original has a scalloped pale roof edge, and
the new straight timber band is too broad/dark. Source camera 1 shows a real
branched sapling in place of disconnected round clumps, but its canopy is
still much sparser and darker than the original. The denser column ivy also
reads as a dark, oversized leaf strip. The overturned chair remains absent.

The earlier passing no-render gates predate this source refresh. Paired hard
gates, every full-size orbit view, current-mesh Chris/Jill native story and
walk checks, performance and localized east-wall lighting remain open. Keep
this candidate private; no main/play installation is justified yet.
