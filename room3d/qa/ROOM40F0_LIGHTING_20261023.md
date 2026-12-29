# Security room source-profile draft — 2026-10-23

ROOM40F0/40F1 source-profile component; native review below. Not installed
yet and not a full-room acceptance. All three
HD views inspected. Actual pendant bulb object 8 is centered at
[6127,-3960,8062]; four conserved sphere samples inside radius 70 share
energy 1.8. The conical shade remains a real shadow caster; glow geometry
is excluded from casters by Room3D.cpp. Warm-neutral [1,.96,.84], reach
10000, radius 75. Old floating light.0 disabled.

Door lens object 10: box [2150,11960,2170,12720], top -4050,
bottom -3880. Three longitudinal midpoints emit at x2182 (12 beyond its
east face), y-3965, z12086.667/12340/12593.333; total 1.5 conserved,
reach 7000, radius 60. No extra fitting invented. Ambient [.055,.060,.045],
exposure 1.40, no scattering or flicker. One reading source reference
resolves to seven explicit physical-fixture samples. Source count and
conserved energies checked.

Owner limits remain: intercom/conduit missing, rack straps painted,
white bloom band lower and more even than the art. No native, frame-time,
walk, door, bag/item or story acceptance. This draft does not establish
DoD 10 or finished-room approval. No duplicated texture export generated.

Ten focused lighting checks, platform boundary and diff checks passed.
Exact-runtime offline bake: 5272 triangles, 3898.15 ms cold; cache
`room-v1-b09792bf-924449e4.bin`, SHA256
`c824f1998ac0768f7cbc84e763b93488a8fb4daef3d30b313c6972b071eb6eb4`.
All 23 installed owner inputs were unchanged across the bake.

## Native fixture preflight correction

The first queued review failed before launching the game: the private
fixture linked OBJ/MTL sidecars but omitted texture filenames with a material
suffix, including room40f0-iron-shade.png. This is test-fixture failure, not
a game/lighting result. No gameplay observations or captures were emitted;
partial copied outputs were removed. Both fixture directories now link the
complete 23-file frozen owner manifest, and each OBJ's actual mtllib plus
every map_Kd dependency is checked before acquiring the GPU lease.
All owner hashes still match. A fresh review is queued under the same
source-v1 tag after clearing the never-launched partial directory; no stale
results are reused. Native acceptance remains pending.

## Native source-profile component reviewed

Both actors passed34/34 observations (Chris135.69s, Jill132.68s).
All fourteen captures inspected: fixed views0/1/2 and four pendant/door
lens free views per actor. Both physical fixtures illuminate adjacent
surfaces; the pendant shade keeps the ceiling darker and the door lens
casts the frame's contact shadow. The green plaster remains readable with
darker lower corners. The coarse ridges at the door/cornice shadows and
multiple small glints inside the shade remain existing shadow/specular
quality limits; no caster was removed to hide them. The flood-water
overlay crosses the lower walls, furniture and actor in this fixture
state; its broader renderer investigation is unresolved. Missing owner
props and simplified materials remain as recorded above.

The source lighting component is selected for publication, subject to
branch integration/tests/Windows build and guarded install. This is not
DoD10, shader-quality completion, walking, drainage/puzzle, bag pickup,
door, story or full-room acceptance. Fixture placements are not traversal.
Runtime SHA256:
`929ec8c78dca6c63e7b1d0c42b3af48304f1a975aa6d0c9744004ba8a5cde186`.
Mesh SHA256 both actors:
`969eb21922ca68c3b9deda6e7b219034ea7ec0fecad5ca17907573ff315c1f63`.
NVIDIA1280x960, SMAA/interpolation, no turbo, canonical texture cache.

chris: whole maximum 3919.55ms; maximum emitted after lighting-ready 108.32ms; twelve-second idle maximum excluding first overlapping window 20.15ms. GPU mean/max 3.182/19.466ms, 5580samples. Mesh preparation 194.2ms.
`[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=68.5 ms render_calls=4`
`[room3d] texture stream ready: 15 full textures, failures=0 render_calls=125 elapsed=2523.4 max_tick=6.50 allocate=0.02 rows=3.91 publish=0.01 ms`

Capture PPM SHA256:
- gameplay-0006.ppm: `56f340d34d9951ba3c8ba4353d6191a3467dfffd4c10d304a62e10986629059e`
- gameplay-0010.ppm: `75b54a2fb9d6f5b2e315c7d4d6936feeb7c87191e7aad881c10b38dfc99da012`
- gameplay-0014.ppm: `e100a0b4f163806332dcd6068c87ecffe9574f2ae6c91bd15440602e7a7e6566`
- gameplay-0020.ppm: `e467d913799cf3a32135854ea753e6e913ec80316a4dbecfb30c17c8fad2143e`
- gameplay-0024.ppm: `b90618042fc141e73e348f818124a62f1b81b06fc62583930a2ec6319d40b8b0`
- gameplay-0028.ppm: `0409546e77ea6542cfe0f9960f73c5eccf9cdc86cf942fc3f9a43b5e66d6fb3a`
- gameplay-0032.ppm: `bb5d977f81e2552fc00e29fbf2d009b68dfa9e8d2f407fb2e8e2d3bf9a335623`

jill: whole maximum 3918.70ms; maximum emitted after lighting-ready 417.49ms; twelve-second idle maximum excluding first overlapping window 20.22ms. GPU mean/max 3.192/20.600ms, 5580samples. Mesh preparation 195.7ms.
`[modern-light] background preparation ready: cached=1 BVH=0.0 shadow=0.0 normals_AO=0.0 total=57.8 ms render_calls=3`
`[room3d] texture stream ready: 15 full textures, failures=0 render_calls=130 elapsed=2620.5 max_tick=7.42 allocate=0.01 rows=5.20 publish=0.01 ms`

Capture PPM SHA256:
- gameplay-0006.ppm: `7c6cc10f05bd0f6bca17e9eee0f4fede7f9404b99e0f1b8ddae928740172dd2b`
- gameplay-0010.ppm: `ac5cdee830461deb80d17387af226c02b1c84b7da617d3ac1470892b1bfbd888`
- gameplay-0014.ppm: `27421c7399c6c55667c4405608b8fec2f0bb618014fa6b5fd5ace03be83b3fd0`
- gameplay-0020.ppm: `3df18c61cc3d6e5f804b1a97180db603ec4c4d6dfb80ae53cd19d04c04cebfd5`
- gameplay-0024.ppm: `04fa919c17ee2af49738e10a5b417c59264cea8deca76f8b68a616a2a7cbbf21`
- gameplay-0028.ppm: `dfd316455a05b450e95c7153330e66a7cdf29dd9537d665ad231cbc770b2b0e8`
- gameplay-0032.ppm: `7e25172cfcb8272b2f1c0bf1b95be5a505c56beed92cd458a113e1c5b988362d`

Whole/post-ready/GPU windows include startup, streaming, UI and capture
work. Idle observation does not establish a walking frame-rate guarantee.
All15 full maps finish with zero failures; no residency/upload improvement
or strict16.7ms guarantee is claimed. All23 frozen owner inputs still
hash-match. Completed captures/results retained only until guarded install,
then removed under the user's cleanup instruction. Reusable helpers kept.

Publication checks: all215 relevant lighting/deployment/geometry checks
passed in72.667s on explicitly selected llvmpipe (no game-GPU lease).
Windows cross-build succeeded from current main a7ba6d0; src and both build
lists are identical to the tested packed-mip runtime. Boundary/diff passed.
The relinked main PE is b8c737da0801316f184a477f479b2fc99d039d52e9cfd42e273e64183a23847d;
all PE section hashes match the native929ec8c... runtime exactly (header
timestamp differs). No executable replacement is part of this data-only
lighting publication.

## Verified installation and cleanup

Five lighting files installed from main 16be3550338e54576ad3fe2474b54125cdcfe548.
All23 frozen owner geometry/material inputs unchanged; no executable
replacement. Paired exact-cache check hit in55.4228ms. Installed SHA256:

- `mods/Stage4/room40f0.lights`: `399123aa9c3905509048aed1ff7d2596a0ef30da2255924235c62242b5393cba`
- `mods/Stage4/room40f1.lights`: `399123aa9c3905509048aed1ff7d2596a0ef30da2255924235c62242b5393cba`
- `mods/Stage4/room40f0.lighting.json`: `f804e4c7419d2befd4df92131be2fa09dcede4df1b1458f8bc0e9e3ffaf7fd65`
- `mods/Stage4/room40f1.lighting.json`: `f804e4c7419d2befd4df92131be2fa09dcede4df1b1458f8bc0e9e3ffaf7fd65`
- `lighting-cache/room-v1-b09792bf-924449e4.bin`: `c824f1998ac0768f7cbc84e763b93488a8fb4daef3d30b313c6972b071eb6eb4`

Rollback preimages existed in memory only; no retained backup. Completed
review staging/captures/logs removed (368101947 bytes); reusable native,
preflight, measurement and install tools retained. This is source-profile
component installation only; renderer and full-room limits remain above.
