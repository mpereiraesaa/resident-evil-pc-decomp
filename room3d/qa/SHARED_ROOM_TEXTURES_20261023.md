# Repeated room texture uploads: measured asset opportunity

Installed mainc4f1773, Stage4 assets. Parsed OBJ usemtl and matching MTL
map_Kd, deduplicated actual encoded PNG SHA-256 values. Different paths
with matching hashes are exact pixel/mip candidates; this is not a
perceptual similarity or a measured runtime speedup.

| Source → destination | Unique used PNG payloads | Exact shared payloads | Full RGBA mip bytes shared | 8MiB transfer ticks |
|---|---:|---:|---:|---:|
|4020 →4070|10 →15|8|470524536|57|
|4060 →4070|14 →15|3|268435452|32|
|4050 →4060|11 →14|5|285212668|34|

Used-map candidates include any surfaces later replaced by a specialized
runtime path (for example mirrors); runtime residency and actual eligible
maps must still be measured before assigning savings. Byte counts sum all
RGBA mip levels from each PNG's actual dimensions. The tick column is
ceil(bytes/8MiB), the current upload byte budget alone, not elapsed time.
CPU/decode, per-tick time cap, cache bookkeeping and other loads are excluded.

4060→4070's three matching4K maps are planks-ceiling, planks-wall and
wood (4060) / wood-rail (4070). At the source revision inspected,
Room3D.cpp LoadRoomMesh cancels streaming then destroys every unique
s_materials texture on file-stage/room/variant change. Content-keyed
lossless on-disk CPU preparation already exists; GPU allocations have no
cross-room content reuse in that teardown.

Hardware queried locally: RTX3060 Laptop,6144MiB VRAM. Candidate next
step is a strictly bounded residency cache keyed by content, with correct
handle ownership, cancellation, eviction, preview/full distinction and
backend lifetime. Needs actual adjacent-room/return measurements, both
backends, memory-budget and no-stale-handle tests. No implementation,
retained GPU memory or frame-time improvement is claimed here. Renderer
owner contacted before any Room3D.cpp edits.

Exact shared4060→4070 encoded PNG hashes:

- `room4060-planks-ceiling.png` → `room4070-planks-ceiling.png`: `64dde9a91dbf3dbb02e605d558285a85675c2a685cbc71230305acfdd9928daf`
- `room4060-wood.png` → `room4070-wood-rail.png`: `b6200c33b7168d39c5bc848bb55d90d38137f59bccb33af90d9d6b25e385df58`
- `room4060-planks-wall.png` → `room4070-planks-wall.png`: `e57c0bdab7b98bd767f0645359dd4ed797044bd04b955094b6c7edfacc919686`

Both VRAM and the32-bit process address-space peak must stay bounded;
extra residency is not free merely because the GPU has6GiB.
