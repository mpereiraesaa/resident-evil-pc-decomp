#!/bin/bash
set -e
cd "$(dirname "$0")"
P="../texgen-venv/bin/python make_texture.py"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$P generate rug-kilim-ivory --picture --aspect 0.94 --size 1024 --init refs/r1040-rug-cam5-init.png --strength 0.32 --ref refs/r1040-rug-cam5-init.png --seeds 4 --seed 16500 --guidance 6.5 --prompt "antique Caucasian Kazak kilim wool rug, ivory field, three dark umber hooked medallions with small ivory cross and star motifs, scattered small dark diamonds and hooks, several dark brown border bands with tiny repeating motifs, hand-knotted wool pile, crisp edges, perfectly flat top-down scan of the whole rug, evenly lit" --negative "red, blue, green, perspective, floor, wood, furniture, blur, painting, shadow, vignette"
echo ALL-DONE
