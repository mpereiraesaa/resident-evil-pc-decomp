#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G heli-asphalt-i2i --ref refs/heli-asphalt3.png --init refs/heli-asphalt3.png --strength 0.55 --seeds 4 --seed 33040 --guidance 6.5 --prompt "top-down photograph of a rough weathered dark grey concrete pad, coarse aggregate, mottled dark oil stains and water marks, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, paint, lines, letters, tiles, joints, text, perspective, shadow"
$G heli-panel-i2i --ref refs/heli-panel.png --init refs/heli-panel.png --strength 0.5 --seeds 4 --seed 33050 --guidance 6.5 --prompt "close-up photograph of a weathered pale grey cast concrete wall, soft darker grey mottling and faint rain streaks, fine pores, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, joints, bricks, tiles, graffiti, moss, text, perspective, shadow, holes"
echo ALL-DONE
