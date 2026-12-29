# Texture preparation concurrency: CPU time and memory evidence

Installed main19e5899 ROOM40B0 MTL, existing lossless texture-cache.
Used the existing 32-bit `tools/profile_room_texture_prepare.cpp` executable,
no graphics context. Fourteen MTL maps, all cache hits, complete validated
mip chains, zero failures on all nine runs. Summed full mip bytes676843592.
This profiles all MTL map_Kd entries, not the renderer's eligible used-map
set; mirror/specialized surfaces can differ at runtime.

Three runs per worker count in order1,2,4,4,2,1,2,1,4. An unrelated agent's
full test suite was running concurrently. OS page cache was not flushed.
These measurements establish this preparation-path sample, not a controlled
native room-transition improvement or a cold-disk benchmark.

| Workers | Wall ms (three runs) | Median ms | Peak RSS KiB (three runs) |
|---|---|---:|---|
|1|[1257.118, 1199.881, 1200.53]|1200.530|[173772, 173612, 173612]|
|2|[539.012, 508.532, 543.168]|539.012|[329848, 330092, 329772]|
|4|[278.044, 286.974, 292.961]|286.974|[625624, 625784, 625548]|

The current runtime has two TextureStreamWorker threads. Four workers reduce
wall time in this sample but roughly double the profiler's peak resident
memory from322MiB to611MiB; this excludes the active game, GPU upload payloads,
other worker queues, audio/models and renderer allocations. RSS also does not
prove total 32-bit virtual-address headroom. Keep the current production
worker count pending peak address-space measurement and matched in-game
adjacent-room/return timing, cancellation tests and memory-pressure checks.
No production concurrency or GPU residency change made here.

Reproducible local helper: build/local-qa-tools/lighting-003bath-current/cpu_profile.py.
Temporary per-run outputs removed after this receipt; profiler/tool retained.

Profiler executable SHA256 `230582be911523ae8de280d13ba4c23a2b272277231fe77c868f5bbe3e6c8da0`.
MTL SHA256 `96ef01c268eb4874e7a34f6cd6bbbc04cdd29760953136ea85a49d59e27f643d`.

Validated map inputs (PNG SHA256, full mip bytes):

- `room40b0-porcelain.png`: `5319549928b4b60abec1fb5076b48b127f129ff7c47e6f64f898f66f275ce2e7`, 5592404bytes
- `room40b0-linen.png`: `258211324f3b184db02ae2a98adb3e8538cf65708d2d610fa84a764bde185481`, 5592404bytes
- `room40b0-plaster-stain.png`: `29b90bad15b2ddd8b42b527cfd40e22ec739448b1631cb3bfa8343e61c8763a8`, 89478484bytes
- `room40b0-wood.png`: `b6200c33b7168d39c5bc848bb55d90d38137f59bccb33af90d9d6b25e385df58`, 89478484bytes
- `room40b0-planks-floor.png`: `4de11e83c1981380663e726d405109e19a2aa652a3a11417788d8b115906b834`, 89478484bytes
- `room40b0-planks-ceiling.png`: `64dde9a91dbf3dbb02e605d558285a85675c2a685cbc71230305acfdd9928daf`, 89478484bytes
- `room40b0-planks-wall.png`: `e57c0bdab7b98bd767f0645359dd4ed797044bd04b955094b6c7edfacc919686`, 89478484bytes
- `room40b0-doorart-0.png`: `6a59c4c3f6dc4f1b344cf0b20276685caa11a757608b95ff360de91d4319e4e7`, 11184812bytes
- `room40b0-flatart-1.png`: `0e064cea2c4c8004166eadbcdb3f6624c8a8f6417e7d2cfabde83e9581c70fb3`, 1398100bytes
- `room40b0-wood-beam.png`: `2edac26cec215fd74dfe59f0832b08e93df94ca1697ad2ccd0888671a1749374`, 89478484bytes
- `room40b0-iron-tub.png`: `28b2335579ef81ee2de555581cb9d824b8c1edbffa4e20502b5fc9682462a334`, 89478484bytes
- `room40b0-steel-bucket.png`: `bdbb6f254be355319066460855390bd17d9e249030aa10918bd4f5b1dc9865d5`, 22369620bytes
- `room40b0-flatart-2.png`: `035e350ef0f20b0d94875e3831baa9c9e29f428b6441a598c855b2b32fd25113`, 1398100bytes
- `room40b0-flatart-3.png`: `e3713a8cf7c95c1ab02fccb22d044f863553e04c2d6391ca77cb4e8675134d44`, 2958764bytes
