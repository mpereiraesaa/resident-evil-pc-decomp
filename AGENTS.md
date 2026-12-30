# Resident Evil 1 for PC Decompilation Project

## What this is

A decompilation of the 1997 Resident Evil 1 PC release (the USA build, as shipped
by GOG — same binary as the 1997 retail disc). The code is reconstructed as a
Win32 C++ project that reproduces the original binary's behaviour, not a
redesign: original function and global addresses stay in comments, and the
original's quirks are preserved rather than cleaned up.

## Current state

- **USA port: function-complete and playable.** 1800 of 1801 in-scope game
  functions are implemented; the single remainder
  (`ent_setanim_walkto_helper`, `0x0040c3d0`) is documented. The Release build
  has been play-tested end to end by the user. Remaining work is bug fixes and
  new features — not finding missing functions.
- **JPN (Biohazard, MediaKite release): partial.** The Japanese text encoding,
  the message / item-name / item-description / font tables and the save/load
  screen strings are ported, generated into `src/game/JpnTextTables.cpp` and
  selected at runtime with `config.ini [Assets] Version=JPN`. Everything else
  that release has and the USA build does not is **not ported yet**.
- **Linux port: playable.** A native 32-bit binary (`-m32`) shares every game
  translation unit and swaps the platform layer plus the renderer backend
  (SDL2 + OpenGL 3.3 core, ffmpeg for FMV). Verified running on Ubuntu and
  CachyOS, keyboard and gamepad. See `docs/LINUX_PORT.md`.

## Project goal

The USA release is no longer the end of the project. The goal now is to **add
features from other RE1 releases** on top of this port, starting with the
Japanese MediaKite version. Extend behaviour; keep the existing USA behaviour
as the default so the two do not silently diverge.

## Ghidra programs

Two programs are available in the Ghidra project. Both are reverse-engineering
sources for this repo:

| Program | What it is | Use it for |
|---|---|---|
| `ResidentEvil.exe` | USA PC release (1997 / GOG) | the primary source — every address, function and global already in this repo comes from it |
| `Biohazard.exe` | Japanese MediaKite PC release | the features, text and data the USA build does not have; the JPN tables in `src/game/JpnTextTables.cpp` were generated from it |
| `SLUS_001.70` | original PS1 USA release (1997) | PS1-side engine/format analysis; names were aligned to the PC decomp |
| `SLUS_005.51` | PS1 Director's Cut (1997) | Arrange mode, new rooms/enemies/items and other DC-only data; functions/globals named from `SLUS_001.70`. See `docs/PSX_DIRECTORS_CUT_ANALYSIS.md` |

- Query code through the MCP Ghidra server. **If the server is unavailable,
  stop and ask the user for help — do not guess code from memory.**
- Addresses differ between the programs. If an address does not match what
  you expect, ask the user which program is currently loaded.
- When you port something from `Biohazard.exe`, name the program in the comment
  so it is not mistaken for a USA address, e.g. `// 0x004912C0 (Biohazard.exe)`.
- The entry point in the USA program is `main` at `0x00441350`.
- The two PS1 builds are different compilations: their addresses do **not**
  map by a constant offset. Use `tools/psx_align.py` for cross-build mapping.

## Reverse engineering rules

- Comment the original address of every function you rewrite and every global
  you declare.
- Name unnamed functions, globals and locals — and rename them in the Ghidra
  project too, so the next session sees the same names.
- Implement the dependencies of what you port. Do not stub or skip functions;
  this project keeps as much of the original code as possible.
- **Global placement.** Before defining a new global, read
  `docs/MEMORY_LAYOUT.md` and check its original address:
  - `0x00be41e0..0x00be9620` (game-init wipe range) → the global must also be
    cleared by `ResetGameStateBlock()` in `src/game/GameStart.cpp`. The old
    `.gwipe` / `.sched` / `.items` linker sections are **gone**; every global is
    now an ordinary definition and the wipe is an explicit per-name clear.
  - `0x00be9620..0x00be9a3c` (bio card / save block) → a `BioCardLayout` field.
  - Never rely on linker adjacency for a range operation (`memclr`/`memcpy`/
    pointer walk across two different globals) or for past-the-end addressing —
    model the range explicitly. Getting this wrong corrupts memory silently.
  - The "Mechanism" sections of `docs/MEMORY_LAYOUT.md` predate the section
    removal; treat them as history, not as instructions.
- If you cannot test a change yourself (i.e. playing the game), do not assume it
  is solved — ask the user to test and tell you the result.

## Tools (`tools/`)

`tools/` holds decompilation tooling and the verifiers whose artifacts live
there; `tests/` holds the test harness (`check_platform_boundary.py`,
`compile_linux.sh`, `rgba_to_png.py`). Keep that split.

Most tools read the original binaries (`assets/ResidentEvil.exe`,
`assets/Biohazard.exe`) or the shipped assets (`assets/USA|JPN/...`) and print
decoded data — they are how a table is confirmed against the original instead
of guessed. Run them from the repo root.

**Extraction from the original binaries**
- `decode_re1.py` — decode the game's custom text encoding (`PrintFormattedText` / `PrintText8x14` strings).
- `decode_msg_table.py` — decode the global message table from `ResidentEvil.exe` for comparison with the `STR()` sources in `Globals.cpp`.
- `extract_global_messages.py`, `extract_item_descriptions.py` (table at `0x004C6160`), `extract_string_table.py` — pull specific tables out of the original binary.
- `mine_effect_tables.py`, `gen_effect_c_tables.py` — mine the billboard-effect tables and emit them as C initializer lists for `EffectSystem.cpp`.
- `mine_room_scd.py` — dump and decode an RDT's per-frame SCD room script.
- `scd_widths.py` — derive SCD command argument widths from the original's dispatch table (`0x4c1110`).
- `progress_report.py` — how many original functions are implemented in `src/` (needs a Ghidra function-entry dump; see its header).
- `gen_ps1_audio_manifest.py` — name every PS1 sound effect, voice clip and BGM track after the PC `.wav` it replaces (PC slot tables for the candidates, audio correlation to confirm) and emit the asset migrator's `Ps1AudioManifest.h`. Needs a raw PS1 image.

**Verifiers — run them after touching what they cover**
- `verify_msg_encoding.py` — replicates the `STR()` `Encoded` constructor and compares the encoded global messages against the original bytes.
- `verify_msg_fixes.py` — same idea for the fixed `STR()` sources, byte for byte.
- `verify_dc_item_models.py` — cross-checks the Director's Cut item-view mapping (`ItemModels.cpp`) against the generated DC item lookup and the shipped `ITEM_M2` art, and checks `g_ItemsImageBuffer` covers the DC sprite sheet.
- `verify_dc_entity_models.py` — the DC model table (`0x8008d03c`, via the Ghidra bridge) resolved to file names through the disc's ENEMY directory, entity id `0x16`'s handler read out of all 14 PS1 stage overlays, and the models `dc/EntityModels.cpp` names against the overlay.
- `verify_entity_tables.py` — compares the numeric tables in the entity sources with the original executable's data.
- `verify_dc_save_mode.py` — recomputes every `BioCardLayout` offset from the struct and checks it against each field's own comment, the DC mode byte → flag-bit mapping against the PS1 load path, and the overlay font's four CLUT rows against the base glyph block and the PS1 colour columns.

**Asset and file inspection**
- `dump_tim.py` — parse a PSX TIM and write a viewable PPM.
- `dump_ivm.py` — parse an `.IVM` item view (TIM + TMD), render its texture page to a PNG and print both headers.
- `dump_item_pix.py` — render rows of an item sprite sheet (`ITEM_ALL.PIX` / `Item_all_dc.pix`) through `STATUS.TIM`'s palette as a PNG grid.
- `dump_esp_sprite.py` — decode a sprite region of an effspr TIM (pixels + CLUT, with the STP bit).
- `pak_view.py` — view `.pak` background images (LZW → TIM → PNG/PPM).
- `dump_room_masks.py` — per-camera room-mask (overlay) sprite tables from RDTs.
- `dump_init_doors.py` — init-script `door_set` records and other room-action entries.
- `dump_init_scd.py` — an RDT's initialization SCD (header `+0x60`).
- `dor_disasm.py`, `door_script_parse.py` — disassemble / parse the `.dor` door-animation scripts.
- `evt_disasm.py` — an RDT's SCD *event* scripts (the cutscene VM, not the command stream `mine_room_scd.py` handles).
- `sim_zone_walk.py` — simulate the zone-graph walkers with the original's exact memory model over real RDT zone tables.

**Japanese (Biohazard.exe)**
- `jpn_font_table.py` — glyph map of the JPN font (`data\FONT.TIM`).
- `jpn_msg_decode.py` — decode / re-encode the JPN text tables straight from the JPN executable.
- `gen_jpn_text.py` — generate the C++ side from those two (`JpnTextTables.cpp`, `JpnFontTable.h`, and `test_str_jp.cpp`).

**Editors (open in a browser, no build)**
- `rdt_event_editor.html` — RDT event editor; `node tools/test_rdt_editor.js` runs its headless tests (add `--quick` for assertions only).
- `save_editor.html` — PC save-file editor.

**Linux** — `package_linux.sh` and `elf_needed.py`; both are described in the Linux port section above.

**Asset migration** — `tools/asset_migrator/` is a standalone Qt 6 GUI for the
player-facing asset import: a PC tab (a USA/JPN tree from a folder or a disc
image, optional AVI→MP4) and a Director's Cut tab (a PS1 image only, so the
`.STR` CD-XA audio survives; builds the `DC/` overlay, `.BSS`→`.pak`
backgrounds and `.STR`→`.mp4`). It replaces the old `scripts/build_dc_assets.py`
and is **not** part of the game build. Its core is Qt-free C++17, so
`re1am_selftest.exe` runs it headlessly; see `tools/asset_migrator/README.md`.

`test_str_jp.cpp` is **generated** by `gen_jpn_text.py` — do not edit it by hand.

## Code style

- The original is C++ compiled into a Win32 game. The decomp follows that style
  and keeps the original's structure.
- Strictly 32-bit: no 64-bit libraries, types or arithmetic assumptions.
- Capcom's **Marni System** is a DirectX 5 wrapper over the PSYQ (PS1 SDK). On
  modern Windows it is backed by a DX11 / XInput layer (`MarniDX`,
  `MarniXInput`); on Linux by OpenGL + SDL2. Both keep the original Marni method
  set — see `docs/MARNI_SYSTEM.md`.

## Platform boundary

`src/game/` must stay OS-agnostic: no `<windows.h>`, no Win32 API calls.
Everything OS-specific sits behind `src/platform/` (`platform.h` plus `win32/`
and `linux/`). `tests/check_platform_boundary.py` enforces this in CI — run it
before committing.

## Linux port

- `CMakeLists.txt` is the source-of-truth translation-unit list for Linux;
  `Game.vcxproj` for Windows. **Keep both in sync when adding a file.**
- Backends: `src/platform/linux/{platform,input,audio,video,config,crash,main,stubs}.cpp`
  and `src/marni/MarniDX_GL.cpp` + `src/marni/MarniGLFuncs.{h,cpp}` (hand-rolled
  GL loader, no glad/GLEW).
- Build on a 64-bit host with 32-bit support (WSL Ubuntu 24.04 is the reference
  environment):
  ```
  cmake -S . -B build/linux -DCMAKE_BUILD_TYPE=Release
  cmake --build build/linux -j
  ```
  Dependencies and the Arch/CachyOS package names are in the README.
- The binary can be launched from anywhere: assets and saves come from
  `config.ini` (`[Assets] Path`, `[Save] Path`), resolved against the
  **executable's** directory. Defaults are `<exe dir>/USA` and
  `<exe dir>/SAVE` (case-resolved against the filesystem).
- Headless test hooks (`src/platform/linux/main.cpp`):
  `--press <SDL scancode> <frame> [hold]`, `--capture <file> [frames]` (writes
  `RE1CAP <w> <h>\n` + RGBA; convert with `python3 tests/rgba_to_png.py`), and
  `RE1_DEBUGLOG=1` to append trace output to `re1_debug.log` (`=2` adds the verbose traces and audits). A fatal signal
  writes a symbolized `crash.log`.
- Portable bundle for other distributions: `bash tools/package_linux.sh` →
  `dist/residentevil-<version>-linux-x86/` (binary + bundled 32-bit libraries +
  launcher). Game data is never bundled.
- `python3 tools/elf_needed.py <binary>` prints the ELF class and `DT_NEEDED`
  order — use it when a run fails with "error while loading shared libraries".

## VTable calling conventions

When rewriting code that calls through raw vtable pointers (not C++ virtual
methods), check the calling convention used by the vtable's adapter layer:

- **CMarniDirect3D** vtables use `__cdecl` wrappers (`self` as first stack arg)
- **CMarniViewport2** vtables use `__stdcall` wrappers (callee cleans stack, `RET N`)
- **CMarniBits** vtables use `__cdecl` wrappers (`self` as first stack arg)

A mismatch (e.g. calling a `__stdcall` vtable entry with a `__cdecl` function
pointer type) causes Run-Time Check Failure #0 at runtime. See
`docs/CLASSES_AND_VTABLES.md` for the full convention table and adapter
signatures.

## Game design

- Stage directories and room RDT files are 1-indexed, but `g_stageId` is
  0-indexed. Most stage tests use the 0-index form — use the 0-index stage
  constants in `src/game/Types.h`. Some tests use the 1-index form to get the
  absolute index of mansion stages (see the same header).
- When commenting about a stage, use the 1-index number or its name; when
  documenting a memory index, use hex with the 0-index notation.
- **Task-based game logic**: gameplay is organized into tasks scheduled every
  frame (`docs/TASK_SCHEDULER.md`). The engine depends on this system, so adapt
  it exactly — including the naked-assembly stack switch on MSVC.


## Rebuilding a room

One command goes from `room3d/readings/ROOMxxxx.toml` to the packed room; it
works in `build/rooms` and never touches the installed files until `install`:

```
python3 tools/room.py build --draft --previews ROOM1050   # geometry and pictures, no light bake
python3 tools/room.py build ROOM1050                      # full build with lighting
RE1_BUILT=1 python3 tools/play_scenario.py S.json OUT 1 05   # play the built room before installing
python3 tools/room.py install ROOM1050                    # game closed; backs up to build/room-backups
# rooms joined by a walked stair (1:01 2:01 6:01 7:01; 5:03 5:05): build with --keep and install together;
# install then refreshes their stair routes
python3 tools/room.py verify ROOM1050                     # rebuild and compare with the installed room
```

- `verify` is the regression test for the room tools: after changing them, a
  room that was identical to the installed one must still be. It names what
  differs (geometry, textures or lighting).
- The hot paths are C++: `tools/native/room3d_raster.cpp` (camera pictures and
  depth, compiled on demand, `RE1_NATIVE=0` for the Python reference) and the
  packer, which contains the engine's own loader and lighting baker. The
  geometry and texture authoring stays Python.
- Inside a build, textures live in memory (`tools/room3d_images.py`) and only
  the final set is written. Do not read or write them behind its back.

- Installed rooms are widened to real proportions by `tools/room_space.py`; the
  authored rooms are kept in `assets/room3d-original`, and `room.py` compares
  with and installs to those. Never edit a `.r1m` without its `.space`. See
  `docs/ROOM_PROPORTIONS.md`.

- Lamp strength is changed without a rebuild by `tools/room_light.py` (the
  `lamp_gain` of the profiles in `room3d/lighting`); see `docs/MODERN_LIGHTING.md`.

## Playing the game from the command line

`tools/play_session.py` plays the real game through the pad, for reproducing
bugs and checking a change in play. See `docs/PLAY_SESSION.md`, which also has
the best-ending route and `RE1_WATCH`, the write watchpoint for memory bugs.

## Installed Room3D assets and disk caches

- Retained runtime content belongs in `assets/`: current rooms in
  `assets/room3d`, HD models/skins/animations in `assets/hd-models`, backgrounds
  in `assets/hd-backgrounds`, imported packs in `assets/mods`. The development
  play folder's `mods` directory links to `assets/room3d`; root `mods` links
  to `assets/mods`. Keep these aliases for existing tools; do not create copies.
  `build/` holds binaries, experiments, temporary exports/QA, environments and
  caches. Source readings/profiles/tool code stay in their tracked folders.

- Identical generated `.obj`, `.png`, and `.r1p` files inside the play folder
  may be hard linked across room variants. **Never overwrite an installed file
  in place** (including `cp`, `shutil.copy2`, `Path.write_text/write_bytes`, or
  opening it with `w`). Replace the directory entry using a fresh temporary
  file and rename. Use `atomic_copy2`, `atomic_write_text`, or
  `atomic_write_bytes` from `tools/room3d_storage.py`; shell copies must use
  `cp --remove-destination`. This prevents editing one variant from modifying
  another. Never hard link source libraries or tools into the generated room
  dataset. Its explicit directory mount is the sole play-folder asset view.
  Shared installed files are read-only on Linux to catch accidental writes;
  the atomic helpers create independent writable replacements.
- After room installs, run `python3 tools/room3d_storage.py
  build/room3d-playtest --apply` with the game closed. The main lighting
  installer and room batch exporter do this compaction automatically.
- Texture caches default to 4096 MiB; lighting caches to 1024 MiB. Both evict
  oldest used entries on preparation workers. Preserve `.r1p` previews when
  clearing caches. Caches are generated locally and are excluded from releases.

- One format and one size limit per kind of asset: `docs/ASSET_FORMATS.md`.
  `python3 tools/check_assets.py` enforces them (also in the tests and after a
  room install). Open source pictures with `tools/texture_library.py`.

## Tests

`build/room3d-tools-venv/bin/python tests/run_parallel.py` runs the whole Python
suite in about three minutes on six low-priority workers, safe beside other
work, and lists the slowest tests; add parts of file names to run only those. A
class of independent slow tests can set `parallel_tests = True`.

Scenario runs delete their copy of the game (`RE1_KEEP_RUN=1` keeps it), and
`room.py install` deletes the room's build folder and keeps one backup per room
(`--keep` keeps all). Do not leave whole-game or whole-library copies behind.

## Build

- **Windows**: `build.bat` (Release) / `build_debug.bat` (Debug), MSVC v145
  (VS 2026) locally; CI uses v143. `WholeProgramOptimization` **must stay
  disabled** in Release — `/GL` + `/LTCG` miscompiles the task scheduler's naked
  assembly and causes intermittent crashes at room load.
- **Linux**: see the Linux port section above.
