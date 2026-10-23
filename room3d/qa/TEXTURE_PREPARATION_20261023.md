# CPU texture-preparation measurement, 2026-10-23

Added `tools/profile_room_texture_prepare.cpp`, a standalone 32-bit CLI using
the exact runtime PrepareRoomTexture implementation. It accepts an MTL,
cache directory and 1–4 workers, deduplicates map names, and reports per-map
read/cache-preparation times, mip bytes, cache hits and failures. Cache
misses follow the runtime PNG fallback and can populate the chosen cache.
It creates no graphics context and measures no GPU uploads or frames.

Build from the repository root:

```sh
g++ -m32 -O2 -std=c++17 -pthread tools/profile_room_texture_prepare.cpp \
  src/system/PngImage.cpp src/system/TextureCache.cpp src/system/TextureLz4.cpp \
  -o build/profile_room_texture_prepare
build/profile_room_texture_prepare \
  build/room3d-playtest/mods/Stage4/room4050.mtl \
  build/room3d-playtest/texture-cache 2
```

One warm-host run on the installed ROOM4050 maps used two workers:

- 13 unique maps; 13 cache hits; zero preparation failures.
- 7 maps are 4096 square.
- 668,783,004 RGBA mip bytes prepared.
- Wall time 691.635 ms.
- Sum of encoded-file read/hash times 70.132 ms.
- Sum of cache preparation times 1124.071 ms.

Cache preparation includes cache-file I/O, allocation, LZ4 decompression and
validation; all maps were cached, so that column is not PNG-decoder cost.
Summed worker times overlap and must not be compared directly to wall time.
This single Linux-native CPU measurement does not establish Windows/Wine
latency, a cold-storage result or a runtime speedup. The runtime streams
this payload with an 8 MiB/render-call and 4 ms upload budget; these are
separate limits. No limits or runtime behavior were changed.

CLI validation exercised two distinct source images and duplicate MTL
references: cold then warm cache paths preserve dimensions and full mip
byte counts, two workers succeed, invalid worker counts/path references
are rejected, and a missing image returns a failed result and nonzero exit.
The 213 lighting/reading/quality tests, platform boundary and Windows
cross-build also pass. Temporary profiling fixtures are deleted.
