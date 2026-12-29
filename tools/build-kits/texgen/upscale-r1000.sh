#!/bin/bash
set -e
cd "$(dirname "$0")"
U="../texgen-venv/bin/python make_texture.py upscale"
$U candidates/r1000-plaster-10001.png --out library/servant-plaster.png
$U candidates/r1000-linen-10201.png --out library/linen-twill.png
$U candidates/r1000-wood-10301w.png --out library/oak-furniture.png
echo UP-DONE
