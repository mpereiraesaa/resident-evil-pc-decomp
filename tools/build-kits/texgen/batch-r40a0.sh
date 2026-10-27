#!/bin/bash
# make_texture.py takes gpu.lock itself: never wrap this batch in flock.
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G gh-honeyfloor --wrapped-init --ref refs/gh-honeyfloor.png --init refs/gh-honeyfloor-init.png --strength 0.45 --seeds 4 --seed 40940 --lift 6 --guidance 6 --prompt "top-down photograph of a smooth varnished honey oak plank floor, wide boards with staggered joints, a few darker brown boards, fine straight grain, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, knots, cracks, nails, parquet herringbone, tiles, text, perspective, shadow"
# lino picked: 40930
# $G gh-lino --wrapped-init --ref refs/gh-lino.png --init refs/gh-lino-init.png --strength 0.45 --seeds 4 --seed 40930 --guidance 6 --prompt "top-down photograph of old worn olive green linoleum floor tiles, large square tiles in slightly different shades, faint seams, scuffed and dull, realistic photo texture, evenly lit" --negative "cartoon, stylized, illustration, game texture, wood, planks, grass, moss, text, perspective, shadow, pattern"
echo ALL-DONE
