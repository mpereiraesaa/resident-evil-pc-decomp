# Modern room lighting

This is a port addition, with no counterpart/address in the 1997 executable.
It is selected by a `roomSRRV.lights` sidecar and modern presentation
(`ModernCamera=1`). The presentation selection also applies during scripted
camera shots. Rooms without a valid sidecar and classic presentation retain
their previous lighting. `RE1_MODERN_LIGHTING=0` disables the new system for
comparison. This is a room renderer, not a screen-darkening filter.

## Rendering and the six visual features

1. **Structured darkness.** An explicit low ambient term leaves unlit regions
   dark; finite-range lights illuminate particular surfaces. Ambient colour,
   exposure and source strengths are authored per physical room, rather than
   changing when a camera slot changes. Exposure never adapts automatically.
2. **Warm/cold contrast.** Up to 64 coloured point/spot sources represent lamps
   and window light. Range attenuation, spot cones and surface normals determine
   their spill. Colours/intensities are linear light values.
3. **Shadows and characters.** At room load, a median-split triangle BVH traces
   radial shadow depth for every source into a 128-square, six-face atlas.
   Four comparison samples filter each lookup. Receiver-plane depth comparison
   avoids grazing-angle self-shadow banding. The full physical room supplies
   blockers, independently of camera cutaways. Animated TMDs receive the same
   sources/occlusion and cast soft, moving capsule shadows.
4. **Contact shading.** Six short hemisphere rays bake ambient occlusion at
   welded mesh corners, for the ambient term (and a little of the direct
   light, `ContactShade`). Walls are few large polygons, so the shading one
   sees in corners, on stair risers and under furniture comes from the frame's
   depth instead: `mfOcclusion` in `ModernFogShader.h`, 20 samples a pixel over
   about two thirds of a metre, applied before the haze and not to glowing
   surfaces. It runs in the deferred fog pass, in every lit room, with or
   without haze. `RE1_TEST_NO_OCCLUSION=1` turns it off for comparison. Curved surfaces share area-weighted normals across a
   45-degree crease; hard architectural edges stay hard.
5. **Restrained atmosphere.** Bounded, multi-frequency fixture flicker runs on
   the simulation clock. Shadowed single-scattering haze, occluded source glow,
   and small world-space dust motes add atmosphere. Dust uses the same depth
   buffer as the room and actors. A linear, half-float HDR world target feeds a
   local bright-pass bloom, followed by tone mapping. Menus/HUD/fades are drawn
   after composition and do not receive bloom or exposure changes.
   The final pass (`ModernPostShader.h`) also gives bright glass a wide soft
   halo read from the frame's mip levels, a filmic contrast curve with an open
   toe, colours as painted with cool, slightly
   deepened shadows and warm lights, a faint
   vignette, and one 8-bit step of still dithering. `RE1_FILMIC=0` shows the
   plain curve; values between 0 and 1 mix the two.
6. **Consistent exposure.** A single fixed exposure/tone curve finishes the
   world, including character materials. Neither the original camera ID nor
   the follow/scripted camera owner selects a second lighting rig. Upper and
   return storeys use the same rig with the same coordinate translation as the
   room model.

Windows/D3D11 and Linux/OpenGL 3.3 use the same lighting and post-process
function sources in `ModernLightingShader.h` / `ModernPostShader.h`.
Dense animated models retain smooth vertex normals; small legacy TMD packets
reconstruct room positions from linear depth and use geometric face normals.
Both paths receive per-pixel light rather than the original three-light bake.
OpenGL uploads the shared vec4 lighting frame through a std140 uniform block;
the dense vertex path has a separate small camera uniform. Disabled scattering
and completely shadowed direct sources skip their unused shader work.

Source scattering uses a quarter-width/height GPU pass after room and model
depth are complete. A depth-aware full-resolution composite adds it to HDR
before the existing bloom/tone pass. Extinction, ambient fog, direct lighting
and optical coronas retain their forward equations. A thin surface absent from
the reduced depth samples runs the original four marches at that pixel instead
of borrowing background fog. The reduced buffer stores RGB scattering and
normalized depth in RGBA16F; no temporal history is needed.

The optional resources and shaders must be ready before a frame defers its
source scattering. Allocation or compilation failure retains forward fog for
that complete frame. The HDR world owns a sampleable depth resource; classic
depth, interface sprites and source-art rendering keep their existing paths.
The shared Frame is 4512 bytes, with a backend-owned final vec4 for this pipeline
state and framebuffer dimensions. That transient state is excluded from both
current and historical lighting-cache keys.

For deterministic backend comparison only, `RE1_TEST_FORWARD_FOG=1` selects the
original forward path for the process. Normal play chooses the GPU path when
available. With debug logging, a one-time `[modern-fog] composite active` record
confirms that the deferred path actually ran. The additional real-driver gate
is `python tools/check_modern_fog_gpu.py --out <private-output>`; it checks
foreground/clear-depth preservation, shadowed spot/point sources, HDR bloom,
RGBA16F low depth, alpha and scalar/std140 parity. Native checks remain required.

The modern room path replaces baked vertex illumination with material colour
(or white for textured albedo). Art-derived textures can still contain baked
shading; they are not measured PBR scans. Physically neutral generated albedo
and carefully authored fixtures give the most predictable results.

## Material response

An optional MTL line supplies:

```
re1_surface ROUGHNESS METALLIC BUMP EMISSION
```

| Field | Range | Meaning |
|---|---|---|
| roughness | 0.08–1 | GGX highlight width |
| metallic | 0–1 | blend dielectric F0 toward the material's linear colour |
| bump | 0–1 | texture-luminance height, up to 25 room units |
| emission | 0–20 | linear self-illumination, contributing to HDR bloom |

Examples: varnished wood `.28 0 .12 0`; marble `.24 0 .06 0`;
brass `.25 .85 .04 0`; plaster `.9 0 .12 0`;
lit glass `.2 0 0 2.5`. Bump changes shading, not silhouette/collision.

A material that says nothing gets the polish of its family when the room is
loaded (`DefaultSurface` in `Room3D.cpp`): marble, tiles, boards, armour,
copper, stone and rock by name; everything else is plaster. Roughness 2 is no
polish but the night sky (`mlNightSky`): `soot.open` and `sky` get it, moving
clouds with the moon behind them, drawn from the view direction alone.

Outdoors a **negative** fifth `fog` value is ground mist (`mlMist`): it lies on
y 0, thins out by knee height and drifts; -0.8 is a night garden, -0.5 thin.

Each room is installed twice, `room???0` for Chris and `room???1` for Jill:
name both to `apply`. `tools/room_light.py apply ROOM ...` gives installed rooms the air, lamp
colours, strengths and gain of their profiles without a rebuild.
**Uneven shine.** `SurfaceWear` in `Room3D.cpp` gives each family of material
names a kind and amount of wear, and `mlWear` in the shared shader draws it: 1
damp patches, runs and pools on stone, 2 worn wax on wood, 3 scuffs on metal, 4
sheen on tiles. It follows the place in the room, so it needs no pictures and
crosses faces without a seam. Kind 5 (`statue`, `stone.bust`,
`stone.sculpture`) is no wear but a soft fill and rim light (`mlSoftFill`) that
keeps faces turned from the lamps readable. `RE1_WEAR=0` turns both off.

**Tones.** Repeated things share one model and one picture. A material name
ending in `.toneN` (1 to 8) is drawn in the tint and with the wear of `kTones`.
In a reading: `tone = N` on any object; crates and cartons are dealt tones and
a slight turn by themselves. `RE1_TONES=0` turns them off.

Explicit material values override the initial modern-only family defaults:
matte `.85 0 0 0`, wood/door/parquet `.38 0 .08 0`,
brass/iron/steel `.3 .8 .04 0`, and `glow`/`emissive`/`shade` emission 2.5.
The defaults have no effect on classic lighting.

## Authoring a rig

`room3d/lighting/ROOM*.toml` authors all 44 non-empty mansion source
layouts. Stage 6/7 returns and character suffix 1 select the same profile.
Paired dining, main-hall and right-stair storeys inherit the lower physical
profile with the mesh's Y translation. Sibling `_*.toml` files supply initial
room-family settings; each room can override any setting without changing
geometry. These are lighting profiles, not whole-room visual acceptance.

The mansion exporter resolves the real builder sources: explicit `[[light]]`,
sconces, wall lamps, individual chandelier bulbs, object lamps, lamp posts and
windows. It uses the fixture's actual level and wall line. Do not add another
explicit light for a fixture already represented by one of those records.
Stable references (`sconce.0`, `window.0`, `chandelier.0.bulb.0`, etc.) support
per-source `[override."reference"]` tuning or `enabled = false`. Windows may
supply cool inward spot light; they are not inferred from bright texture pixels.

By default a sconce keeps its existing single source. Supported built candle
sconces and `twin_globe` sconces can use their individual flame/bulb centres:

```toml
[kind.sconce]
emitters = "geometry"
```

This divides the fixture's total intensity among its sources and preserves its
colour, range, radius, flicker and phase. Parent fixture overrides still apply;
provenance names children `sconce.N.bulb.K` and retains `fixture_ref`. A parent
`enabled = false` removes all its children. Unsupported sconce geometry is
rejected in this mode; a per-fixture `emitters = "point"` override retains its
single source. Exported rigs remain bounded to 64 sources.

Opal `gas_globe` wall lamps can instead distribute their existing energy
inside the built globe:

```toml
[kind.wall_lamp]
emitters = "sphere"
samples = 16
```

The exporter resolves the globe centre and radius from `globe_lamp` geometry
(including wall orientation, fixture level and scale). Fibonacci nodes lie at
85% of its physical radius, inside the glass; the fixture intensity is divided
equally between them. `samples` must be an integer from 1 to 64, and the complete
room must still fit the 64-source limit. Parent offsets, colour, range, flicker
and phase apply to every node; provenance uses `wall_lamp.N.sample.K` plus
`fixture_ref`. Unsupported fixture shapes are rejected. Point mode remains the
default and ignores this optional geometric metadata. This samples a finite
emitter; room ambient remains an authored approximation of indirect bounce.

Candle chandeliers with frosted hexagonal shades can combine
`chandelier_sources = "geometry"` with `[kind.chandelier] emitters = "sphere"`.
Each shade then exposes a 64-unit inscribed emission volume at its actual
centre (`y + 23`), bounded against the generated shade faces in the tests.
Eight samples per shade keeps an eight-arm fixture within the 64-source limit.
Unshaded candles and default point-mode exports are unchanged.

Table-style lamps also expose their actual 40-unit bulb sphere, centred at
`base - height + 210`. `[kind.object] emitters = "sphere"` opts into finite
sampling; tests bound the samples against the generated bulb faces and verify
fixture power is conserved. Existing point positions and rig bytes are unchanged.

Each source still has a point/spot shadow map. `radius` controls optical glow;
it does not make that shadow map an area emitter. Expanding lamps must be
measured before adopting it in a room. The private 64-source main-hall experiment
remains unaccepted because of shadow quality and frame time; the selected B
profile retains its existing source layout.

Run with the Room3D tools Python environment:

```
python tools/room3d_mansion_lighting.py ROOM10B0 --assets /path/to/assets \
  --out /path/to/mods/Stage1/room10b0.lights
python tools/room3d_mansion_lighting.py ROOM2071 --assets /path/to/assets \
  --out /path/to/mods/Stage2/room2071.lights
```

Each export includes `.lighting.json` with physical fixture provenance and the
storey translation. `build_reading` attaches the profile after writing a mesh;
`room3d_readings_batch.install` carries it to both character variants. Rooms
without a profile retain their existing export behavior. The explicit
`room3d_modern_lighting.py` exporter remains available for standalone profiles;
inherited mansion profiles also require `--assets`.

`stage_mansion_lighting.py --source-mods MODS --assets ASSETS --out SNAPSHOT`
freezes existing OBJ/material/texture bytes and generates all 176 sidecars in an
isolated mod tree, with dependency hashes. It never writes into the source mod
folder. `--override ROOM=OBJ` stages a separately reviewed model when needed.
The four nominal source RDT slots 1100, 1190, 2000 and 20C0 are four-byte empty
stubs, so they are excluded rather than given invented rooms or fixtures.

The OBJ and its navigation fingerprint remain unchanged by lighting export.
`.lights` is resolved next to the selected OBJ; package it with that mesh.
The isolated runtime fixture installer carries `.proj`, `.cameras`, `.stairs`,
`.layout` and `.lights`. `audit_room_lighting.cpp` uses the real parser/BVH to
flag emitters outside room bounds or immediately enclosed by opaque hardware.
This audit does not replace native image review.

The bounded text format is:

```
modern_lighting 1
ambient .010 .014 .024
exposure 1.4
fog .000008 .045 .060 .090 .035
# source glow, dust
 effects .10 .004
# x y z range linearR linearG linearB intensity flicker phase radius reserved
light 1000 -3000 2000 6500 1 .8 .5 2 .025 0 80 0
# zero-based light index, outgoing unit direction, cosine of outer spot cone
spot 0 0 0 1 .5
```

Leading whitespace/comments are accepted. The runtime rejects malformed,
non-finite, out-of-range, excessive or unsupported records as a whole and logs
the rejection. It keeps legacy rendering for that room. A source must be placed
in air, not inside opaque fixture hardware; lit glass/glow geometry does not
block the static atlas. Opaque room/furniture geometry does.

### Lamp gain

Open rooms and the follow camera need more light than the fixed cameras did.
`lamp_gain G` in a rig multiplies the strength of its lamps; `lamp_gain_from N G`
does so from light N on, for the second half of a joined room pair. The profile
key is `lamp_gain`. `python3 tools/room_light.py` lists, applies and tries gains on
installed rooms without a bake; positions and shadows stay. A game built before
this line existed rejects such a rig, so install the new executable with it.

A rig holds 64 lamps; the game refuses a longer one and then lights nothing.
Rooms joined by a stair share one rig: when both together have more, each tube
of the far room becomes one lamp (`join_lights` in `tools/room3d_join.py`).
`tools/check_assets.py` names a rig over the limit.

### Matching the 1997 pictures

The first film look took a quarter of the colour away and the lamps were yellow,
so red carpets and green wallpaper read grey-brown. `RE1_FILMIC_COLOUR` (1 = as
painted, 0.74 = the first look) and `RE1_FILMIC_DEPTH` (how early dark tones sink;
a fifth at most, so unlit rooms stay readable) try other values without a build.

To compare a room, film it from the original camera (`film 1 <eye> <target> <eye>
<target> <focal>` with the numbers of the RDT camera) beside its background. The
hall, dining room and green corridor have whiter lamps than `_MANSION`, a lower,
cooler ambient, and helper spots (`[[light]]` in the profile) where the 1997
picture lights the carpet and the table without showing a lamp. Adding a lamp
needs `room.py build` of every copy of the room; `room_light.py apply` only
changes lamps that are already there.

The open-air rooms, the caves, the art room and the first lab passages were 1.3 to
2.9 times as bright as their 1997 pictures (mean brightness, up to three cameras a
room). They are now 0.8 to 1.6 times: the shoulder camera needs a little more light
than the fixed ones, above all at night. Mist (the fifth `fog` value) hides black,
so night rooms keep it at -0.4 or weaker.

Another 56 rooms were darker or greyer than their pictures, down to half the
brightness. Their lamp strength, exposure, `tint` and `ambient` now follow the mean
colour of the picture, corrected by eye where a wall and a lamp pull apart. The blue
haze of `_MANSION` greyed every dark corner and is now neutral. Do not trust the
measurement where the original camera stands outside the rebuilt room (1:15 camera
0), where the picture decodes as stripes (3:07, 5:15), or during a cutscene (5:14).

If a surface stays black under a lamp, look at its texture before adding light: a
`rug` in a `static_paint` room is cut from the picture, and the 2:04 runner was
near black there. `art = false` on the rug gives it its library texture.

## Validation and shader caches

```
g++ -m32 -std=c++17 -O2 tests/test_modern_lighting.cpp -o /tmp/light-test
/tmp/light-test
python -m unittest discover -s tests -p 'test_room3d*m*lighting.py'
python tools/build_modern_lighting_shaders.py --verify
python tools/check_modern_lighting_gpu.py --out /tmp/light-gpu-check
python tests/check_platform_boundary.py
```

The C++ test checks the actual 32-bit parser, BVH intersections, cube directions,
16-bit radial depth encoding, contact occlusion and state reload. The optional
real-driver GPU check verifies a moving caster darkens its footprint and moving
it away restores illumination; bloom spreads outside an HDR emissive patch
without brightening a remote black region. It writes numerical results and
three diagnostic images. It requires `moderngl`, NumPy, Pillow and a GL context.
Run native Windows and Linux game tests as well; shader/unit checks alone do
not establish room quality, visibility during combat or traversal safety.

Wine 8's bundled HLSL compiler does not support the required control flow.
`ModernLightingBytecode.h` contains nine matching DXBC programs, used when
runtime compilation fails. These are compiled versions of this project's own
shader sources, not Microsoft's DLL. The JSON manifest binds exact sources and
header bytes, so `--verify` rejects a stale cache.

Regeneration requires a native **x86** `d3dcompiler_47.dll` beside the helper in
the chosen build directory:

```
python tools/build_modern_lighting_shaders.py --build-dir build \
  --wine-prefix /path/to/an/idle/private/wineprefix
```

The development compiler came from Microsoft's SDK installer CAB, using the
Winetricks `d3dcompiler_47` x86 extraction recipe:
`https://download.microsoft.com/download/B/0/C/B0C80BA3-8AD6-4958-810B-6882485230B5/standalonesdk/Installers/2630bae9681db6a9f6722366f47d055c.cab`.
CAB SHA256: `d0440eb81c532dc23639c0c63f2fcde9deddb23bb4cce01c19ac6b96cc3e269d`;
DLL SHA256: `efbdbbcd0d954f8fdc53467de5d89ad525e4e4a9cfff8a15d07c6fdb350c407f`.
The DLL/CAB remain local build dependencies and are not shipped or committed.

## Current limits

- Static blockers are baked at visit load, with an initial CPU cost. They do
  not update for animated/moved room geometry until the room reloads.
- Dynamic shadows are soft capsule approximations, not exact skinned-model
  silhouettes. The current budget is eight actor capsules including the player.
- The surface response has direct-light GGX highlights; it has no reflection
  probes, environment-map reflections, global illumination or ray tracing.
- Four volume samples and finite shadow-map resolution trade precision for
  cost. Very large rooms or grazing/fine geometry need targeted review.
- Only authored sidecars enable the system. The prototype and automated
  component checks do not constitute full mansion, enemy/combat, Jill or
  cutscene playthrough acceptance. Existing room-geometry defects remain open.
- Linux now has real room mesh rendering, matching presentation transforms,
  colour-base pose replay, and the same feedback-driven test-key/screenshot
  protocols. Those hooks are opt-in; normal SDL input remains the default.

Keep native runs, dependency fingerprints, reviewed full-size images and honest
unmet conditions under the local QA evidence directory. Room art direction and
whole-room acceptance are separate from renderer correctness.

Candle chandeliers can opt into `chandelier_sources = "geometry"` at room-profile
level. This matches the furniture builder's arm count, half-step angle and flame
centre (`y - 22`), or the vertical centre of a frosted shade. Each fixture keeps
its summed legacy source strength when its arm count differs. The default
`"legacy"` retains existing rigs. ROOM1080 uses this mode for its three
five-candle chandeliers; its six table lamps and eight windows remain separate
visible sources. This option changes lighting only, never the room model.

A lamp's own body: a globe's bracket and back plate, a hand's breadth from the
light, fill its view and used to throw hard black bars up the wall.
`ModernLight::dropLampBodies` keeps out of the baked shadows every triangle that
lies wholly within 450 units of a source and is not wall, floor or ceiling. A
larger fitting can be named `*.lamp` instead (`metal = "brass.lamp"`,
`wax = "paper.lamp"` on a `[[sconce]]`): that material never casts. After a
change to the baker, `python3 tools/room_light.py relight [ROOM ...]` bakes the
installed and the authored rooms again without rebuilding them.

Static shadows are read from 128-square cube faces through a 3x3 quadratic
B-spline of depth comparisons (`mlVisibilitySurface`): 2x2 left the grid visible
as saw-teeth on raked trim. It costs about 2 ms a frame more in the main hall at
1080p (6.3 to 8.5 ms, `RE1_GPU_PROFILE=1`) and lets the hall's upstairs sconces
cast shadows.

Characters and props are sampled with anisotropic filtering and mips under the
modern lighting; `RE1_MODEL_SAMPLING=point` compares with the original nearest
sampling, which the classic view keeps. Effect sprites (smoke, spit, splashes)
are enlarged four times through a smooth filter on a worker thread and swapped in
a frame or two after the room opens (`SpriteSmooth.h`, `EffectSheets_Update`); `RE1_MODERN_FX=0` keeps the original pixels.
