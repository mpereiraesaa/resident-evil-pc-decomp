#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G olive-marble-paper --ref refs/r1010-wallpaper.png --lift 4 --seeds 3 --seed 11000 --guidance 6.5 --prompt "dark olive green faux marble wallpaper, faint pale cream veins and hairline cracks wandering across, soft cloudy mottling, aged painted wall, flat scan, evenly lit" --negative "tiles, grid, frame, border, text, bright"
$G stained-ceiling --ref refs/r1010-coffer.png --lift 2 --seeds 3 --seed 11100 --guidance 6 --prompt "old warm reddish brown plaster ceiling, soft darker water stains and blotches, faint mottling, aged, flat scan, evenly lit" --negative "beams, wood, tiles, grid, cracks pattern"
$G mahogany --ref refs/r1010-mahogany.png --lift 8 --seeds 3 --seed 11200 --guidance 6 --prompt "polished dark red mahogany wood, straight fine grain with subtle figure, satin varnish, flat scan, evenly lit" --negative "knots, planks seams, nails, panels"
$G red-floorboards --ref refs/r1010-planks.png --lift 10 --seeds 3 --seed 11300 --guidance 6.5 --prompt "dark reddish brown varnished hardwood floor seen from directly above, long straight boards running vertically, thin dark seams between boards, polished, fine wood grain, flat scan" --negative "weathered, rustic, cracks, grey, parquet, herringbone, perspective"
echo ALL-DONE
