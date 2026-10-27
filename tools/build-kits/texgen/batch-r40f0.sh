#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-sec-wall --wrapped-init --ref refs/gh-sec-wall.png --init refs/gh-sec-wall-init.png --strength 0.45 --seeds 4 --seed 41500 --guidance 6 --prompt "front view photograph of an old pale yellow-green painted plaster wall, a band of white cloudy efflorescence blooms with billowing rounded tops across its middle, flat green paint above, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, clouds in sky, bricks, tiles, text, perspective, shadow"
$G gh-sec-low --wrapped-init --ref refs/gh-sec-low.png --init refs/gh-sec-low-init.png --strength 0.5 --seeds 4 --seed 41510 --guidance 6 --prompt "front view photograph of a dark grey-green painted plaster wall base, mottled with damp stains, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, text, perspective, shadow"
$G gh-sec-floor --wrapped-init --ref refs/gh-sec-floor.png --init refs/gh-sec-floor-init.png --strength 0.5 --seeds 4 --seed 41520 --guidance 6 --prompt "top-down photograph of an old grey-green concrete floor veined with dark branching cracks like marble, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, tiles, polished marble, text, perspective, shadow"
echo ALL-DONE
