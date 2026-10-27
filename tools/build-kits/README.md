# Build kits (copies of scripts that live under build/)

`build/` is not tracked, but these scripts were written there and exist
nowhere else. Each folder is a byte-for-byte copy, taken 2026-10-27, of
the same-named folder under `build/`:

- `qa-kit/`: room gate, rebuild/install, walk and review scripts,
  `room-flow/` (env, light try/review/walk/install, publish, sign).
- `texgen/`: the per-room texture generators behind the library materials
  in `assets/room3d-textures`, the `batch-r*.sh` runs, and `memslot.sh`
  (the shared memory-slot lock).
- `teaser-kit/tools/`: trailer assembly tools.
- `local-qa-tools/`: loose QA runners.
- `skin-shader/`: skinned-model shader sources.

The scripts find their inputs relative to where they sit in `build/`
(`Path(__file__).resolve().parents[1]` is `build/`, `cd "$(dirname "$0")"`,
`texgen/library/`). Run them from `build/<folder>`, or copy them back
there. To restore a lost kit: `cp -a tools/build-kits/<folder> build/`.
