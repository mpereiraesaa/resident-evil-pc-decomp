"""lightcheck.py REVIEWDIR ROOM : compare a lightreview.sh run with the original art.

The captures (session/gameplay-*.ppm, cameras 0..N-1 in order) are cropped to their 4:3 centre and
measured against build/room3d-evidence/room<x>/camera<N>-original.png (the room's own art; for stage
6/7 rooms the revisit backgrounds), else the HD art of the room's stage. Prints mean RGB and the
native/original ratio per camera and writes REVIEWDIR/check.png (native | art, one row per camera).
Means include the actor and native fixed views frame wider than the art: compare tone and level,
then look at check.png at full size.
"""
import glob, os, sys
import numpy as np
from PIL import Image

B = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))  # .../build
d, room = sys.argv[1], sys.argv[2].lower()


def crop(im):
    im = im.convert('RGB'); w, h = im.size; c = h * 4 // 3
    return im.crop(((w - c) // 2, 0, (w - c) // 2 + c, h)) if w > c else im


def art(c):
    ev = f'{B}/room3d-evidence/room{room}/camera{c}-original.png'
    hd = f'{os.path.dirname(B)}/assets/hd-backgrounds/Stage{room[0]}/RC{room[0]}{room[1:3].upper()}{c:X}.webp'
    for p in (ev, hd):
        if os.path.exists(p): return Image.open(p).convert('RGB')
    return None


rows = []
for c, f in enumerate(sorted(glob.glob(os.path.join(d, 'session', 'gameplay-*.ppm')))):
    a, o = crop(Image.open(f)), art(c)
    m = np.asarray(a).reshape(-1, 3).mean(0)
    if o is None:
        print(f'cam {c}: native {m.round(1)} (no art)'); rows.append((a, None)); continue
    om = np.asarray(o).reshape(-1, 3).mean(0)
    print(f'cam {c}: native {m.round(1)} art {om.round(1)} ratio {(m / np.maximum(om, 1e-3)).round(2)}')
    rows.append((a, o))
if rows:
    W = Image.new('RGB', (1280, 480 * len(rows)))
    for i, (a, o) in enumerate(rows):
        W.paste(a.resize((640, 480)), (0, 480 * i))
        if o: W.paste(o.resize((640, 480)), (640, 480 * i))
    W.save(os.path.join(d, 'check.png'))
