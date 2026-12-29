#!/bin/bash
set -e
cd "$(dirname "$0")"
P="../texgen-venv/bin/python make_texture.py"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$P generate door-walnut-diamond-b --picture --aspect 2.0 --size 640 --init refs/door-walnut-diamond-init.png --strength 0.35 --ref refs/r1040-door.png --seeds 4 --seed 16400 --guidance 6.5 --prompt "antique victorian walnut interior door, two tall raised panels each inlaid with a diamond parquetry lozenge of four triangular walnut veneers with crossing grain and thin light stringing, bevelled mouldings, rich warm polished walnut, front orthographic photograph, museum quality" --negative "glass, window, knob, handle, wall, perspective, blur, orange lines"
$P upscale candidates/tapestry-sofa-16100.png --out library/tapestry-sofa.png
$P upscale candidates/corridor-plaster-green-16002.png --out library/corridor-plaster-green-base.png
$P upscale candidates/rug-ivory-medallion-16200.png --picture --out library/rug-ivory-medallion-raw.png
echo ALL-DONE
