"""lab5000.py OUT wall|floor|rust|mesh : the layouts the laboratory family
(stage 5) is generated from, matched to the HD art of ROOM5000 (cams 0-3;
the east wall rectified frontally from cam 1, the floor top-down from
cam 2). `wall`: smooth pale grey poured concrete, faint broad mottling,
sparse thin dark hairline cracks and scribbles, a few small dark spots.
`floor`: the same concrete a shade darker and greyer, scuffed with darker
smears and spatter. `stain` (ROOM5010's tunnels, cams 0-6, top-down from
cam 2): pale cream concrete with broad brown water-stain blotches and tide
lines, a few thin dark cracks. `rust`: rust-orange painted steel, worn, darker
streaks running down and pitted spots. `mesh`: the orange expanded-metal
diamond mesh of the lab's grilles (cams 2, 3, 4): diamonds 160 wide by 90
tall with dark openings. Used as the img2img start image for texgen
(--wrapped-init). One repeat 3000 x 3000 at 1024 px (`mesh`: 800 x 800),
seamless."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out, kind = sys.argv[1], sys.argv[2]
N = 1024
rng = np.random.default_rng(50000 + ("wall", "floor", "rust", "mesh", "stain").index(kind))
px = N / 3000


def noise(sig):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode="wrap")
    return n / n.std()


def fold(img):
    a = np.asarray(img, np.float32) / 255
    return np.clip(sum(a[i * N:(i + 1) * N, j * N:(j + 1) * N] for i in range(3) for j in range(3)), 0, 1)


def cracks(count, width, length):
    c = Image.new("L", (3 * N, 3 * N), 0)
    d = ImageDraw.Draw(c)
    for _ in range(count):
        x, y, a = rng.uniform(N, 2 * N), rng.uniform(N, 2 * N), rng.uniform(0, 2 * np.pi)
        pts = [(x, y)]
        for _ in range(int(rng.uniform(*length))):
            a += rng.normal(0, 0.6); x += 10 * np.cos(a); y += 10 * np.sin(a); pts.append((x, y))
        d.line(pts, fill=int(rng.uniform(150, 255)), width=width)
    return fold(c.filter(ImageFilter.GaussianBlur(0.8)))


if kind in ("wall", "floor"):
    base = np.array([0.66, 0.66, 0.63]) if kind == "wall" else np.array([0.55, 0.55, 0.53])
    img = base * (1 + 0.03 * noise(1.0) + 0.05 * noise(30) + 0.06 * noise(160))[..., None]
    c = cracks(18 if kind == "wall" else 10, 2, (4, 14))
    img *= (1 - 0.55 * c[..., None])
    spots = np.clip(noise(2.5) - 2.6, 0, 1)
    img *= (1 - 0.6 * spots[..., None])
    if kind == "floor":
        smear = np.clip(noise(40) - 0.9, 0, 1)
        img *= (1 - 0.18 * smear[..., None])
elif kind == "stain":
    img = np.array([0.80, 0.78, 0.72]) * (1 + 0.03 * noise(1.0) + 0.04 * noise(25))[..., None]
    field = noise(70)
    blot = np.clip(field - 0.3, 0, 1.6) / 1.6
    tide = np.exp(-((field - 0.3) / 0.08) ** 2)                    # the stains' darker rims
    brown = np.array([0.55, 0.42, 0.30])
    img = img * (1 - 0.45 * blot[..., None]) + brown * 0.45 * blot[..., None]
    img *= (1 - 0.12 * tide[..., None])
    c = cracks(8, 2, (10, 30))
    img *= (1 - 0.5 * c[..., None])
elif kind == "rust":
    streak = ndimage.gaussian_filter(rng.standard_normal((N, N)), (40, 3), mode="wrap")
    streak /= streak.std()
    base = np.array([0.56, 0.28, 0.12])
    img = base * (1 + 0.05 * noise(1.0) + 0.08 * noise(25) + 0.10 * streak)[..., None]
    pits = np.clip(noise(1.5) - 2.2, 0, 1)
    img = img * (1 - 0.5 * pits[..., None]) + np.array([0.20, 0.10, 0.05]) * 0.5 * pits[..., None]
else:
    W, Hd = 160 * N / 800, 90 * N / 800                     # one diamond's width and height in px
    yy, xx = np.mgrid[0:N, 0:N].astype(float)
    u = (xx % W) / W - 0.5
    v = (yy % Hd) / Hd - 0.5
    u2 = ((xx + W / 2) % W) / W - 0.5
    v2 = ((yy + Hd / 2) % Hd) / Hd - 0.5
    d1 = np.abs(u) + np.abs(v)                                # distance inside each diamond lattice
    d2 = np.abs(u2) + np.abs(v2)
    hole = (np.minimum(d1, d2) < 0.36).astype(float)
    hole = ndimage.gaussian_filter(hole, 1.0, mode="wrap")
    metal = np.array([0.80, 0.42, 0.14]) * (1 + 0.06 * noise(1.0) + 0.06 * noise(20))[..., None]
    img = metal * (1 - hole[..., None]) + np.array([0.05, 0.04, 0.03]) * hole[..., None]
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
# Finishing lab-mesh (2026-10-23, after texgen generate seed 50030 and
# upscale to 4096): the dim HD reference crop left the strands dull brown;
# the strands (luminance above the dark openings) are recoloured to the
# art's bright orange paint, keeping their shading and wear.
# Finishing lab-stain (2026-10-23, after texgen generate seed 50102 and
# upscale): lab_stain_finish.py maps its luminance from brown stains to
# cream concrete (the reference crop's blue light had cooled it).
