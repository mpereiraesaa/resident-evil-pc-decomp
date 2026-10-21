# ROOM20A0 / ROOM70A0 study lighting component (2026-10-21)

The profile in `room3d/lighting/ROOM20A0.toml` uses the three frosted chandelier
shades (eight bounded samples each) and the desk lamp's actual bulb (sixteen
bounded samples). Those are the only 40 exported emitters. The legacy `light.0`
fill is disabled because it duplicates the desk lamp. The teal walls, dark
ceiling and warm desk pool were compared with the original art and with five
full-size game captures. ROOM70A0 shares the source room's built light rig.

The geometry/material inputs are Claude's installed study handoff #90, frozen
before the lighting bake. The private bake cache is
`build/mansion/game-goal-10c/room20a-lighting-area/lighting-cache/room-v1-60d4b5b8-ca8a6e98.bin`.
Re-exporting from the isolated current-main branch produced the same 40-light
rig byte for byte (SHA-256 `9e727160c281e556ce6c9639d066b3dfd0a94a9ccee00d5463ed5d5a1913f2c9`).
The private native capture at 1280×960 with the play HD mods and a staged
`smaa/SMAA.hlsl` support file completed all 24 commands. Its two fixed-camera
22-second holds had median 60.1 and 60.15 FPS after the first two profile
windows. The second view still had transient frame intervals over 25 ms in
its early windows (111/1212 frames across the post-warmup hold); the later
windows settled. A separate 20-command GPU trace confirmed the active SMAA
pass at about 0.14 ms per frame; the same profiler measures about 0.002 ms
when the support asset is missing. In the study trace, early model-rendering
intervals reached 6.6-7.6 ms before settling near 1.5 ms.

The captures show the intended lighting but also the large, low-resolution
freestanding bookcase and green display-case game objects. They dominate fixed
and free views. Claude's walk found two blocked waypoints behind them for
both characters. A separate active-SMAA run with this branch's Windows build
completed 24/24 steps, but its fixed views held only 47.1 and 57.2 FPS after
warmup (minima 46.9 and 56.8), versus 60.1 and 60.15 FPS with the separately
optimized renderer candidate. That older renderer failed the production
performance gate; it was not used to install the lighting.

After the combined renderer reached main `b70815c`, a separate root-main
Windows build completed 24/24 commands and five reviewed views with no
competing workload observations. Its two holds had median 60.2/60.1 FPS,
minimum 59.9/60.1, maximum frame intervals 35.82/34.53 ms. Transient long
intervals remain a smooth-play issue. The Jill return renderer check also
completed 24/24 commands and five reviewed views; it is not a full walk or
story proof.

The lighting component is now installed for ROOM20A0/20A1/70A0/70A1, with
the validated 40-source cache. Both offline bakes confirm the same cache key.
All 50 frozen installed geometry/material hashes stayed unchanged. Backup:
`build/room3d-playtest/backup-20261021-104008-study-lighting`. Only rigs,
provenance and the cache changed; the room is **not signed off**. Legacy props,
blocked waypoints, both-character gameplay and frame pacing remain open.
