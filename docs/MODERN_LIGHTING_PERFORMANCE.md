# Modern lighting performance

The 1996/1997 simulation and cooperative task scheduler remain on their original
thread. Modern graphics preprocessing operates on copies, never on ENTITY, room
scripts, scheduler stacks, input state or renderer objects.

- One cancellable worker prepares static shadow depths, crease-smoothed normals
  and contact occlusion. A room change supersedes stale work without joining it
  on the game thread. Only the render thread uploads buffers/textures.
- A versioned, content-bound cache stores that deterministic result. Its key
  covers triangle positions, material smoothing/caster identity and light
  positions/ranges. The reader checks dimensions, payload integrity and finite
  normals/AO. A changed/invalid cache is rebuilt. These files are disposable,
  unlike authored room assets or saves.
- Room image loading has at most two decoder jobs in flight. Each owns its
  file/buffers; graphics uploads remain on the render thread. PNG decoding uses
  bounded Huffman lookahead, bulk LZ copies and a reserved scanline buffer.
- Power-of-two texture mipmaps generate on the GPU in D3D11 and GL. Unsupported
  D3D formats, non-power-of-two images and `RE1_CPU_MIPS=1` use the previous CPU
  box filter. GPU reference tests allow at most 2/255 rounding difference.
- Disabled optical coronas skip their GPU shadow samples entirely. Per-frame
  lighting, shadow lookup, materials and HDR bloom already execute on the GPU.
- No room graphics load before a valid RDT camera or during FMV presentation.
  Navigation revision validation reads OBJ bytes without decoding/uploading its
  materials. This removes the unrelated initial room-zero texture load.

## Measurements on the local RTX 3060 Laptop test host

These are component timings, not whole-game load-time promises.

| Work | Before | After |
| --- | --- | --- |
| 160,390-triangle hall static preparation | ~22.5 s on render thread | ~65 ms Linux / 71 ms Windows from cache, off thread |
| Uncached right-stair preparation | synchronous | 7.4 s on worker, 447 render calls during preparation (~60/s) |
| Hall render-thread initial/final buffer upload | part of blocking bake | ~62–86 ms each in warm runs |
| Largest hall mesh/material load | ~15.9 s | ~7.8–8.1 s in the final two-room run |
| Three real 4K PNG decodes | 1.22–1.41 s each | 0.85–0.98 s each (~30% reduction) |
| Pointless initial room-zero graphics load | ~9.1 s | absent |

Cold texture/model I/O and uploads still have a loading cost. This pass removes
long static-light baking from the game thread; it does not claim fully streamed
room assets or zero-cost first entry. The hall's harsh hardware shadows and
existing geometry/art defects remain separate visual limitations.

## Cache production and installation

Default cache directory: `lighting-cache/` beside the executable, independent of
the launch working directory. A read-only directory simply disables persistence.
`RE1_LIGHTING_CACHE_DIR` selects a different existing/writable directory for QA.

The headless tool bakes the generated room OBJ/MTL subset using the exact runtime
math and cache key. It needs no GPU, window, RDT, original executable or engine
state. Compile and run from the repository root:

```sh
g++ -m32 -std=c++17 -O2 -pthread tools/bake_room_lighting.cpp -o build/bake_room_lighting
mkdir -p build/lighting-cache
build/bake_room_lighting room.obj room.lights build/lighting-cache
```

The v5 mansion snapshot has all 44 source caches precomputed (about 581 MiB),
reused by corresponding character/return variants. Its cache manifest binds each
bake to the frozen OBJ/rig and file hash. `install_mansion_lighting.py
--cache-manifest PATH` carries them through the same preimage checks,
backup/rollback and installed-file verification as the room assets/executable.

## Validation

32-bit regressions cover reference shadow/AO parity, cached payload corruption,
changed geometry/rig binding, superseded jobs, shutdown, stair revision/arrival
handling, concurrent PNG decoding and CPU mip filtering. Deflate regressions
exercise 168 dynamic/fixed/stored/RLE streams, including mixed stored-block
boundaries and output limits. Real 4K textures and PNG representations also match
Pillow's RGBA bytes. Real-driver tests cover moving shadows, light 31, the last
atlas row, local HDR bloom, finite outputs and mip generation.

QA lighting inspections can set `RE1_QA_WAIT_LIGHTING=1` so captures wait for the
final static preparation while rendering continues. Windows automated runs can
set `RE1_TEST_HIDDEN=1` together with background/file-input test flags; this
activates their internal input handler without showing or focusing a window.
These flags do not alter ordinary launches.
