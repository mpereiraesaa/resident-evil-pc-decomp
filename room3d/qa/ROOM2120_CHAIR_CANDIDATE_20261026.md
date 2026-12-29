# ROOM2120 / ROOM7120 fallen-chair candidate

Private branch only. The camera-1 HD art shows a cane chair overturned between
the potted tree and east wall. This candidate adds a closed tipped bentwood
chair using the same joint layout as the standing chair. Its floor position
comes from the camera-1 RDT ray through the chair's visible feet. The new
`object` is appended after the existing ivy so the earlier QA object IDs stay
stable in both readings.

Three source trials were built and the earlier two deleted. The third used an
85-degree lean and a 1.5-scale cane frame. Its camera-1 mesh bounds are
approximately x 133..182 and y 147..186 at 320 x 240, against the HD chair's
rough x 129..186 and y 149..189. The full camera-1 preview shows the fallen
chair by the tree; camera 0 does not expose it. The mesh has 4,564 triangles,
9,516 vertices, and stays 26 units above the floor and inside both walls.

This is a source-fit candidate, not a room sign-off. The cane still reads
darker and more rigid than the photographed wicker, and the sapling and ivy
remain simplified. The reviewed trial's geometry is the final pose, but its
object list predates the final append-only reading order. A fresh paired build,
gates, native source review, walks, lighting and performance checks are still
required before main or play-folder publication. No screenshots are retained.
