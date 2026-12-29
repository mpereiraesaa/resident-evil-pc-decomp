#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G courtyard-bark --ref refs/courtyard-bark.png --lift 12 --seeds 3 --seed 30400 --guidance 6.5 --prompt "smooth pale grey tree bark of a beech or hornbeam trunk, fine horizontal lenticels, faint vertical streaks, subtle lichen patches, close-up photo texture, flat even light" --negative "rough deep furrows, pine, birch white, moss heavy, text, leaves, background"
echo ALL-DONE
