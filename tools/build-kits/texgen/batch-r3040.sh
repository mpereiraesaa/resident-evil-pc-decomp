#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G guard-block --wrapped-init --ref refs/guard-block.png --init refs/guard-block-init.png --strength 0.5 --seeds 4 --seed 34000 --guidance 6 --prompt "photograph of an old wall of big squared grey stone blocks in regular courses, weathered rounded edges, dark damp stains and green moss in the joints, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, game texture, plastic, bricks, ivy, leaves, text, perspective, shadow"
$G guard-flags --ref refs/guard-flags.png --init refs/guard-flags.png --strength 0.5 --seeds 4 --seed 34010 --guidance 6 --prompt "top-down photograph of old broken pale grey flagstones on dark earth, irregular cracked slabs with moss and soil in the gaps, damp, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, bricks, tiles, grid, leaves, text, perspective, shadow"
$G guard-boards --ref refs/guard-boards.png --seeds 4 --seed 34020 --guidance 6.5 --prompt "close-up photograph of a weathered grey timber wall of horizontal wide planks, old silvered wood with grain and cracks, dark gaps between the boards, realistic photo texture, evenly lit, front view" --negative "cartoon, stylized, illustration, paint, nails, text, perspective, shadow, vertical boards"
echo ALL-DONE
