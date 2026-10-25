# Room3D cold texture previews

The authored PNG remains the full-resolution source. A room build now writes
`material.png.r1p` for material maps larger than 512 pixels. The companion
contains a 512-pixel-or-smaller RGBA mip, the source PNG's two XXH32 keys and
byte length, its dimensions, and a payload checksum. The installer renames
the companion alongside the room-prefixed PNG.

At room entry the loader reads the source PNG bytes for its key, then chooses
the normal full cache thumbnail or the matching `.r1p` companion. Small PNGs
up to 512 pixels decode directly. A large PNG with no valid companion keeps
the previous asynchronous full-texture path, so an older mod cannot stall
room entry while decoding several 4K maps. The full 4K texture streams and
replaces the preview in the background. A stale or corrupt companion cannot
substitute for changed source art.

In a local 32-bit test with `lab-wall-cool.png` at 4096×4096, a cold PNG
decode/reduction took 1,580 ms; the matching companion took 1.36 ms after
reading the source. Its 512×512 RGBA pixels exactly matched the later warm
cache thumbnail. The existing 32-bit texture-cache test, Windows cross build,
paired Python companion/install test and 51 reading/lighting tests passed.
In a cold native ROOM40E0 test with twelve mapped materials and no full
texture cache, the companion path uploaded twelve 256–512px previews in
136.2 ms (`cached=0`) with no texture failures. Full-detail streaming then
completed in 7,328 ms with a maximum reported game tick of 8.79 ms. A second
cold run on the same executable, with no companions, kept the previous 1×1
placeholder path: the preview stage took 73.4 ms and the twelve full textures
completed in 4,139 ms. These were separate runs under variable host load, so
the full-stream times are observations rather than a controlled speedup claim.
The companion run confirms the user-visible textures appear at room entry.

The room builder and installer write companions for new rooms. For rooms that
were installed before this change, run
`build/room3d-tools-venv/bin/python tools/install_texture_previews.py build/room3d-playtest/mods` once.
It reads only `map_Kd` entries, validates their paths, and reuses previews for
byte-identical source PNGs. The files are disposable caches; deleting them
returns to the asynchronous full-texture path.
