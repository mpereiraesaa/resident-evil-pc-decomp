# Room3D cold texture previews

The authored PNG remains the full-resolution source. A room build now writes
`material.png.r1p` for material maps larger than 512 pixels. The companion
contains a 512-pixel-or-smaller RGBA mip, the source PNG's two XXH32 keys and
byte length, its dimensions, and a payload checksum. The installer renames
the companion alongside the room-prefixed PNG.

At room entry the loader reads the source PNG bytes for its key, then chooses
the normal full cache thumbnail, the matching `.r1p` companion, or a bounded
PNG decode fallback. The full 4K texture still streams and replaces the
preview in the background. A missing, stale or corrupt companion cannot
substitute for changed source art.

In a local 32-bit test with `lab-wall-cool.png` at 4096×4096, a cold PNG
decode/reduction took 1,580 ms; the matching companion took 1.36 ms after
reading the source. Its 512×512 RGBA pixels exactly matched the later warm
cache thumbnail. The existing 32-bit texture-cache test, a native compile of
both changed translation units, the paired Python companion/install test and
51 reading/lighting tests passed. Whole-room cold timing and Windows cross
build remain to be measured before main publication.
