#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
P="../texgen-venv/bin/python make_texture.py"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$P upscale candidates/gh-sec-low-41512.png --out library/gh-sec-low.png
$P generate gh-sec-wall --wrapped-init --ref refs/gh-sec-wall.png --init refs/gh-sec-wall-init.png --strength 0.32 --seeds 4 --seed 41530 --guidance 5.5 --prompt "front view photograph of an old pale yellow-green painted plaster wall with a band of faded whitish efflorescence stains, soft blotchy cloud-like edges, flat paint, realistic photo texture, evenly lit" --negative "relief, embossed, sculpted, ornament, foam, raised plaster, cartoon, illustration, sky, bricks, tiles, text, perspective, shadow"
echo ALL-DONE
