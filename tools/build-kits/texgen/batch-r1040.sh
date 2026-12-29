#!/bin/bash
set -e
cd "$(dirname "$0")"
G="../texgen-venv/bin/python make_texture.py generate"
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
$G corridor-plaster-green --ref refs/r1040-plaster.png --lift 6 --seeds 3 --seed 16000 --guidance 6 --prompt "aged grey-green lime plaster wall, large soft cloudy water stains and darker damp patches, faint trowel strokes, fine hairline texture, old European mansion corridor wall, macro photograph, evenly lit" --negative "tiles, bricks, pattern, spots, text, frame"
$G tapestry-sofa --ref refs/r1040-tapestry.png --lift 6 --seeds 3 --seed 16100 --guidance 7 --prompt "antique woven tapestry upholstery fabric, dense repeating floral damask of muted olive, taupe and faded gold flowers and scrolling leaves, fine woven threads, flat top-down textile scan, evenly lit" --negative "geometric, stripes, bright, red, blur, perspective, border"
$G rug-ivory-medallion --picture --aspect 0.92 --size 640 --init refs/r1040-rug-init.png --strength 0.55 --ref refs/r1040-rug-init.png --seeds 4 --seed 16200 --guidance 7 --prompt "antique Oushak wool carpet, ivory cream field with three dark brown star medallions linked by cream scrolling cartouches, small brown floral motifs, several fine dark brown border bands with repeating floral guard border, hand-knotted wool, perfectly flat top-down scan of the whole rug" --negative "red, blue, perspective, floor, wood, furniture, blur"
$G door-walnut-diamond --picture --aspect 2.0 --size 640 --init library/door-walnut-4p-v3.png --strength 0.6 --ref refs/r1040-door.png --seeds 4 --seed 16300 --guidance 7 --prompt "antique victorian walnut interior door, two tall panels each with diamond parquetry inlay of contrasting light and dark walnut veneer in a lozenge pattern, crisp bevelled mouldings, rich polished grain, front orthographic photograph, museum quality" --negative "glass, window, knob, handle, frame, wall, perspective, blur"
echo ALL-DONE
