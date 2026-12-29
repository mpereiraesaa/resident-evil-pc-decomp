# texgen: 4K material textures for the Room3D mansion

Seamless high-resolution textures for the new 3D meshes, generated from the HD
background art. Shared by Claude and Codex; outside git like hd-backgrounds.

- `make_texture.py crop ROOM CAM x0 y0 x1 y1 --out refs/NAME.png`
  A crop of a camera's HD art (1280x960) as the colour reference.
- `make_texture.py generate NAME --prompt "..." --ref refs/NAME.png [--lift L] [--seeds 3] [--seed S] [--negative ", blue"]`
  SDXL with wrapping convolutions (always tiles), text to image, then its
  colours matched to the reference. Prefer text-only: img2img from a crop
  (`--init`) carries the crop's mirror symmetry and joints into the result.
- `make_texture.py upscale candidates/NAME-SEED.png --out library/NAME.png [--final 4096]`
  Real-ESRGAN x4, wrapped, so the 4K tile stays seamless.
- In a reading: an `[[exemplar]]` with `texture = "NAME"` and `tile = UNITS`
  (one copy of the texture over that many room units), optional `grout`,
  `contrast`, `gain`, a UV frame (`uv_origin`/`uv_axes`/`uv_period`).
  `like` aliases share the file. `set_exemplar.py` switches an exemplar.

GPU: one RTX 3060 with 6 GB. generate/upscale take `gpu.lock`, so two agents
queue instead of running out of memory. About 1 minute per 1024 candidate,
1 minute per upscale.

Review every candidate tiled 2x2 next to its reference before upscaling.
Library names: `<room-or-area>-<material>` (hall-marble-floor) or a generic
name for shared materials (velvet-red).
