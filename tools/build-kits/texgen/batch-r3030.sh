#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G heli-asphalt --ref refs/heli-asphalt2.png --seeds 4 --seed 33020 --guidance 7 --prompt "top-down photograph of a rough weathered dark grey concrete pad, coarse exposed aggregate texture, scattered dark oil stains and tyre scuffs, pitted, a few hairline cracks, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, paint markings, lines, letters, tiles, bricks, joints, text, perspective, shadow"
$G heli-panel --ref refs/heli-panel.png --seeds 4 --seed 33030 --guidance 7 --prompt "close-up photograph of a weathered pale grey cast concrete wall, fine pores and pinholes, soft darker grey mottling and faint vertical rain streaks, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, joints, bricks, tiles, graffiti, moss, text, perspective, shadow"
echo ALL-DONE
