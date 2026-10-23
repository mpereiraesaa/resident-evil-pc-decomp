# Security room source-profile draft — 2026-10-23

Private ROOM40F0/40F1 draft; not installed or visually accepted. All three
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
