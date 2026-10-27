#!/bin/bash
# showall.sh ROOM... : trial-build each room from $RF_W and write art|build pairs to $RF_S/r<room>/show (sheet.png).
source "$(dirname "$0")/env.sh"
for R in "$@"; do
  l=$(echo ${R#ROOM} | tr A-Z a-z); D=$RF_S/r$l
  rm -rf $D/try $D/show; mkdir -p $D/show
  $PY $K/trybuild.py $R $D/try 2>&1 | grep -i -E 'error|traceback'
  $K/polite.sh $PY $K/show.py $D/try/room$l.obj $R $D/show 2>&1 | grep -i -E 'error|traceback'
  $PY - $D <<'PY'
import sys, glob
from PIL import Image
d = sys.argv[1]
fs = sorted(glob.glob(f'{d}/show/cam*.png'))
w = 960
ims = [Image.open(f).resize((w, w * 960 // 2560 * 2 // 2)) for f in fs]
s = Image.new('RGB', (w * 2, ims[0].height * ((len(ims) + 1) // 2)))
for k, i in enumerate(ims):
    s.paste(i, ((k % 2) * w, (k // 2) * i.height))
s.save(f'{d}/show/sheet.png')
PY
  echo "$R done: $D/show/sheet.png"
done
