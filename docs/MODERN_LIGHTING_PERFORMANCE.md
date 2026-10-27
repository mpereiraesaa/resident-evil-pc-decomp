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
- Room image loading first reads a filtered level no larger than 512×512.
  Up to four short preview jobs overlap source reads; two persistent workers then
  prepare full images. The original game keeps rendering during those jobs.
  All workers own their files/buffers and touch no engine or GPU state.
- Room texture mip chains are prepared once with the assets. Runtime uploads
  use 1 MiB row chunks within a requested 4 ms / 8 MiB frame budget. Completed
  textures replace stable preview handles atomically, so cached draw lists never
  sample incomplete data. This avoids the GL driver's measured 145–185 ms
  GenerateMipmap stalls. Other texture creation generates mipmaps on the GPU,
  using the shared CPU filter only where the device cannot.
- The lossless texture cache is keyed from the entire source PNG, shared across
  identical files and checked for dimensions, lengths and payload integrity.
  Missing/stale/corrupt/unwritable caches fall back to PNG preparation on workers.
  The v3 file stores the filtered preview plus an LZ4-compressed complete RGBA
  mip chain; its base pixels are byte-identical to the original decode.
- Disk caches have finite budgets: 4096 MiB for textures and 1024 MiB for
  lighting. Valid reads refresh the use time; worker startup and completed
  writes remove the oldest used entries. Files that do not match the exact
  cache filename format, symlinks and authored assets are excluded. Limits can
  be overridden with `RE1_TEXTURE_CACHE_MB` and `RE1_LIGHTING_CACHE_MB`; `0`
  disables new persistence. Open files can temporarily exceed the limit on
  Windows until a later cleanup. Missing textures still display their `.r1p`
  preview and stream their unchanged full PNG/mips on workers. Revisiting an
  evicted room can take longer to reach full texture/lighting quality.
- Texture workers have at most two queued results and two active jobs. A room
  change supersedes old jobs without joining on the game thread. Large consumed
  buffers are also freed on workers. GPU resources remain render-thread owned.
  The optional GL 4.2 immutable-storage path retains a GL 3.3 fallback.
- Unchanged rigs with up to 32 sources can migrate a valid old 32-source cache.
  The reader verifies the old geometry/source key, checksum and corner data,
  retains all existing samples and adds unused white atlas rows for the 64-source
  layout. Compact storage omits those unused rows on disk and checks the
  reconstructed payload on read. It writes a distinct new cache and leaves the old file intact. A
  corrupt/mismatched old cache follows the normal worker bake path.
- OpenGL uploads one std140 lighting frame after each lighting update and
  reuses it across room/model draws, avoiding repeated large uniform arrays.
- Fully occluded direct sources skip their capsule/BRDF work. Disabled source
  scattering or zero extinction skips all four volumetric shadow marches.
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

Caches are generated locally and are not release download assets. Offline cache
manifests below are optional development/measurement inputs. Their installation
is trimmed to the same budgets; a developer preparing a larger temporary study
can explicitly raise the environment limits.

Installed generated OBJ, PNG and `.r1p` files with identical SHA-256 and mode
share one inode within the installed mod tree. This retains every original path
and byte, without linking tools or source libraries to the installation. Room
updates must use atomic replacement (`room3d_storage.atomic_copy2` or
`atomic_write_bytes/text`), so replacing one variant detaches only that variant.
On Linux shared files are read-only to reject accidental in-place edits; the
copy helper creates independent writable files for later build/QA edits.
The lighting installer and batch exporter compact after installation. To inspect
or apply storage maintenance to an existing play folder:

```sh
python3 tools/room3d_storage.py build/room3d-playtest
python3 tools/room3d_storage.py build/room3d-playtest --apply
```

The tool refuses application while the game is running in that folder. Hard
linking requires a filesystem that supports it; a failed link retains the old
file. Ordinary asset copies remain readable on filesystems without hard links.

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

## Preparing textures before deployment

The baker and runtime are self-contained 32-bit C++: pinned LZ4 1.10.0 and xxHash
0.8.3 are vendored under `src/third_party/` with BSD-2-Clause notices. No extra
system library or Windows DLL is needed. Binary packaging carries the licenses.

```sh
g++ -m32 -std=c++17 -O2 tools/bake_room_textures.cpp \
  src/system/PngImage.cpp src/system/TextureCache.cpp src/system/TextureLz4.cpp \
  -o build/bake_room_textures
python3 tools/bake_mansion_textures.py --snapshot SNAPSHOT --out CACHE_DIR \
  --baker build/bake_room_textures --jobs 4
```

The frozen v5 snapshot has 1,306 PNG references sharing 474 distinct encoded
images. The verified v3 cache including all mips is about 2.79 GiB. The baker
compares every base pixel and every mip byte against the reference, then records
source/cache SHA256 values. `install_mansion_lighting.py
--texture-cache-manifest CACHE_DIR/texture-manifest.json` verifies coverage and
carries these files through preimage checks, backup/rollback and final hashes.

The default directory is `texture-cache/` beside the executable.
`RE1_TEXTURE_CACHE_DIR` selects another directory; `RE1_TEXTURE_CACHE=0` exercises
the uncached worker path. New images do not require changing a manifest at
runtime: the source content changes the key. Regenerated caches are disposable.
`RE1_DEBUGLOG=2` adds per-image component telemetry. F12 reports now include
`textures_ready`; visual QA waits for full texture and lighting readiness.

The time budget bounds work submitted by the streamer, not driver latency.
Resource allocation can exceed the requested budget. This does not claim every
game frame or the original simulation is free of stalls. Filtered previews are
temporary; complete textures keep the original resolution and pixel values.

### Texture streaming validation (2026-10-19)

The earlier 7.8–8.8 second synchronous material load above is superseded:

| Measured component | Final native GL | Final D3D11 via Wine |
| --- | --- | --- |
| Hall initial model/material preparation | 0.74–0.76 s | 1.13 s |
| Full-resolution hall stream | 3.10–3.50 s, 166 render calls | 3.52 s, 163 render calls |
| Largest texture streamer update | 23.14 ms (allocation 21.25 ms) | 7.28 ms |
| Completed texture publication | 0.04–0.05 ms | 0.01 ms |
| Right-stair initial model/material preparation | — | 0.61 s |

Native and D3D fixture stress runs overlapped; these component measurements are
not a controlled cross-platform benchmark. Initial room availability uses filtered
previews; full resolution arrives while rendering continues. GL preview deletion
uses nonblocking GPU fences and deferred collection, avoiding the additional
62 ms deletion stall found during profiling. Driver allocation can still exceed
the 4 ms requested submission budget.

`texture-stream-retirement-linux` and `texture-stream-final-windows` cover two
room IDs each. All twelve full-size final captures were reviewed after full mip
readiness and bound to snapshot geometry/materials/rigs and executable hashes.
The original hard shadows/art limitations remain; no new traversal/combat claim.
`texture-stream-final-linux` additionally advised eviction of all 474 generated
cache files before launch, avoiding a global kernel cache flush.

32-bit tests cover preview pixels/dimensions, exact full image round trips,
corrupt/truncated/mismatched/out-of-range caches, concurrent atomic publication,
job supersession, bounded producer queues and shutdown. The asset baker verifies
every byte of every prepared mip against `MarniBuildMipChain`, in addition to base
pixel parity. Six deployment checks include source/snapshot binding, safe names,
cache hashes and layout. The platform boundary and both game builds pass.

### Installed-folder check

The actual play-folder smoke (`installed-texture-stream-v1`) passed after `fsync`
and advisory `POSIX_FADV_DONTNEED` for 520 installed cache/hall dependency files
(3.27 GB), with no global kernel cache flush. Normal new-game inputs reached the
modern hall; the reviewed 1280×960 diagnostic has `modern_lighting=true` and
`textures_ready=true`. The existing config bytes are unchanged. This remains a
startup smoke rather than an end-to-end playthrough or FMV frame-pacing proof.

The same host/config's initial hall model/material preparation fell from
8,827 ms to 1,252 ms (about 86% less). Full-resolution streaming took 3,541 ms,
with 160 render calls; the largest texture-stream update was 5.73 ms. Initial
room availability and complete high-resolution readiness are distinct timings.

A deliberately truncated-cache fixture (`texture-stream-cancel-check`) retained
valid hall previews but forced 19 full textures through worker PNG fallback.
The hall job was superseded before completing; the right-stair room then reached
all three inspection stops with full textures and zero failures. The unit tests
also cover cancellation with producers waiting on a full result queue.

Implementation commit `47614db`; backed-up install receipt:
`build/room3d-playtest/backup-20261019-183545-mansion-lighting/receipt.json`.
The plan changed 476 files (474 cached images, executable and license notice).
Completed executable SHA256:
`3346474a45b3687fa710ad15480e773cb0f4243d3d1e3f3e1bb65328b02b1159`.
Generated experiment caches were pruned after verification; current source and
installed cache files share storage. Authored assets, WIP and captures remain.

## 2026-10-21 renderer component evidence

See `room3d/qa/PHYSICAL_EMITTERS_20261021.md` for measured gallery frame times,
verified32-source cache migration and the rejected64-emitter hall experiment.
These checks preserve the selected B profile and do not constitute a room
visual or gameplay sign-off.
