# Asset formats and sizes

The game looks like one of 2000-2010 and its data should weigh like one. Each
kind of file has one format, shared by the tools and the game, and each folder a
size limit. `python3 tools/check_assets.py` checks both; the test suite and every
room install run it.

| Data | Format | Written by | Read by |
|---|---|---|---|
| Rooms, `assets/room3d/Stage*/*.r1m` | packed room, revision 2: distinct corners, 16-bit shadow steps, LZ4 | `tools/room3d_pack.cpp` | `src/game/Room3D.cpp` |
| Room textures, `assets/room3d/lib/*.dds` | DXT1/DXT5 with mips in an LZ4 block (`R1LZ`); materials 1024, art 2048 | `tools/room3d_pack.py` | `src/game/Room3D.cpp` |
| Source pictures, `assets/room3d-textures/*.webp` | WebP quality 95, longest side 2048 | `tools/texture_library.py` | the room tools only |
| Backgrounds, `assets/hd-backgrounds` | WebP | `tools/` upscalers | the game and the room tools |
| Letters, `assets/hd-backgrounds/hires/misc` (4 files) | lossless WebP, 8 times the original sheet | `tools/hd_font.py` | `src/marni/MarniSystem.cpp`, `MarniLoadClassicHdPixels` |
| Character models, `assets/hd-models` | `.r1mesh`, `.r1skin` | the sculpting tools | the game |
| Remodelled cast and weapons, `assets/hd-models/reborn` | `.r1skin` version 5: 38-byte vertices with material and tone ([REBORN_MODELS.md](REBORN_MODELS.md)) | `tools/reborn_models.py`, `tools/reborn_weapons.py` | `src/game/SkinnedEntity.cpp` |

## Adding things

- **A picture:** `tools/texture_library.py add FILE`, or let a script write a PNG
  into `assets/room3d-textures`. Room tools use a PNG at once, before the WebP of
  its name, and the next `room.py install` converts it. Read pictures with
  `texture_library.load(name, library)`, never by path: the extension may differ.
  The old generators in `tools/build-kits` open `.png` names; give them the
  `.webp` when running one again.
- **A room:** `tools/room.py install` packs it, stores the two players' identical
  rooms once, drops textures no room names, deletes its build folder, keeps one
  backup and runs the check.
- **A new kind of file:** pick its format here first, add it to
  `tools/check_assets.py` with a limit, and write it through one shared function.
- **A limit is passed:** look at what grew. Raise the number in `LIMITS` only for a
  feature that needs it, in the same commit.

## Why these

Measured on 72 pictures, against the 4096 master scaled without DXT: a texture
packed from the master has 38.8 dB, from a 2048 copy 38.8, from this WebP 38.3.
DXT, not the source, sets the quality. The library went from 4.4 GB to 0.23 GB.
Rooms: "Compact storage" in [MODERN_GAMEPLAY.md](MODERN_GAMEPLAY.md).
