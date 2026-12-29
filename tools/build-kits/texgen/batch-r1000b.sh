#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G r1000-planks2 --ref refs/r1000-planks.png --lift 8 --seeds 3 --seed 10400 --guidance 6.5 --prompt "dark brown varnished hardwood floor seen from directly above, long straight boards running vertically, thin dark seams between boards, smooth polished surface, subtle fine wood grain, old mansion floor, flat scan" --negative "weathered, rustic, cracks, knots, grey, barn wood, parquet, herringbone, weave, perspective"
echo ALL-DONE
