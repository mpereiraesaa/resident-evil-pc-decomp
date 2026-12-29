# ROOM40B0/40B1 bathroom source-profile review

Both HD cameras reviewed. Neither contains a visible fitting; retain the
reading's overhead spill helper at [5000,-3100,8000] without inventing a
lamp. Warm color[1,.95,.80], intensity1.5,range7000,radius100,no flicker.
Ambient[.075,.072,.048], exposure1.45, no scattering. One exported source.

Source-profile component only, not full room, final shadow quality, camera
safety or gameplay acceptance. Both actors completed30/30 observation commands; all12 images inspected
full-size. Two fixed views plus four free poses per actor, NVIDIA1280x960,
SMAA/interpolation enabled, QA_TURBO0. The warm fill keeps tub enamel and
wall fittings readable. Repeated streaked timber, conspicuous diagonal
dado texture, solid block basin, narrow box toilet and flat rug/towel detail
remain fidelity limits. A small red floor triangle by Jill’s foot appears
in fixed view1; cause unverified. Actor occlusion limits the low fittings
in free views. No normal walk, item, door, story or camera-safety sign-off.

Exact-runtime cachec6eb60f4-806d7d05, cold offline909.816ms, matching variant
warm67.6091ms; offline timing is not a room-entry frame pause.8328triangles
per variant. Frozen owner material/geometry inputs remain unchanged.


215 relevant checks, platform boundary/diff checks and Windows cross build
passed. Private packed-mip optimization is excluded from this runtime.
Reviewed mesh SHA256 `a849a8e228826b15883dd1dde45da6d129d54509b279d24941c5b9fb01a19fc8`;
PE SHA256 `ad3242f5db8dd3b332fd011f3e14b6ea7bf6f5099474a3568c313df5193050df`.

| Measurement (ms) | Chris | Jill |
|---|---:|---:|
|Whole-session maximum|3920.330|3916.470|
|Emitted frame maximum after lighting-ready|132.560|337.700|
|GPU weighted mean after lighting-ready|2.807|2.845|
|GPU sample maximum after lighting-ready|11.950|10.392|
|Post-capture idle maximum excluding first window|20.540|23.150|

After-lighting-ready includes streaming/captures/view switches; first rolling
window can straddle earlier work. Twelve-second idle interval is between
commands29/30 after three seconds of settling, first window excluded.
Idle observations are not walking or a matched improvement claim. Startup,
texture readiness and frame pacing remain open performance work.

chris: idle maxima[31.79, 20.54, 18.89, 18.0, 18.56, 19.33, 20.1]; GPU samples4980; mesh preparation['178.7']ms.
[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=64.3 ms render_calls=3
[room3d] texture stream ready: 14 full textures, failures=0 render_calls=229 elapsed=4143.5 max_tick=4.74 allocate=0.04 rows=4.37 publish=0.02 ms

jill: idle maxima[33.19, 23.15, 21.26, 20.22, 20.27, 18.71]; GPU samples4860; mesh preparation['157.3']ms.
[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=58.5 ms render_calls=3
[room3d] texture stream ready: 12 full textures, failures=0 render_calls=89 elapsed=1653.7 max_tick=8.77 allocate=0.01 rows=6.05 publish=0.01 ms

Cache 792992bytes, SHA256 `b9b7608af9efc3b23bcf39835c4a7d52ebed95d35dab164146a5de0cf46175ca`. All21 frozen owner inputs guarded at installation.

## Installed receipt

Exactly five lighting files installed against main51dd146; all21 owner
inputs remain hash-identical. Final warm verification56.9505ms. Atomic
replacement with in-memory rollback, no retained backup.

- `mods/Stage4/room40b0.lights`: `411640ef929f831a58685091049f77f3cc2cc3ddd3e0e88ec57f5269a98451a2`
- `mods/Stage4/room40b1.lights`: `411640ef929f831a58685091049f77f3cc2cc3ddd3e0e88ec57f5269a98451a2`
- `mods/Stage4/room40b0.lighting.json`: `1f4c16362a124f7d647512e8eb1c447e51725457850b58dcd8e8e5648ce73931`
- `mods/Stage4/room40b1.lighting.json`: `1f4c16362a124f7d647512e8eb1c447e51725457850b58dcd8e8e5648ce73931`
- `lighting-cache/room-v1-c6eb60f4-806d7d05.bin`: `b9b7608af9efc3b23bcf39835c4a7d52ebed95d35dab164146a5de0cf46175ca`

Completed native captures/logs/session copies and bake staging pruned;
installed assets/cache and reusable local QA tools retained.
