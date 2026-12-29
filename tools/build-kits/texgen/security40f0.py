"""security40f0.py OUT wall|low|floor : the layouts the guardhouse security
room's finishes are generated from (HD art ROOM40F0 cams 0-2; the south
wall rectified frontally from cam 2, the floor top-down from cam 0).
`wall`: the plaster above the dado, one picture the wall's full 5300
height (laid 4000 across by 5300 up, its bottom the floor, the dado's
2000 hiding the lowest 38%): pale yellow-green, a band of white cloudy
patches where the paint has bloomed from about 2100 to 3600 up (their
tops billowing, their bottoms resting along the band), flat green above.
`low`: the 2000-high dado band, darker grey-green, mottled with damp.
`floor`: grey-green concrete veined with dark branching cracks like
marble. Used as the img2img start image for texgen (--wrapped-init). 1024
px square, seamless across; `low` and `floor` seamless both ways."""
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out, kind = sys.argv[1], sys.argv[2]
N = 1024
rng = np.random.default_rng(41500 + ("wall", "low", "floor").index(kind))


def noise(sig, wrap=("wrap", "wrap")):
    n = ndimage.gaussian_filter(rng.standard_normal((N, N)), sig, mode=wrap)
    return n / n.std()


yy, xx = np.mgrid[0:N, 0:N].astype(float)
if kind == "wall":
    up = (N - 1 - yy) / (N - 1) * 5300                         # units above the floor, picture top = ceiling
    green = np.array([0.62, 0.66, 0.46])
    img = green * (1 + 0.04 * noise(1.0, ("reflect", "wrap")) + 0.05 * noise(30, ("reflect", "wrap")))[..., None]
    # The cloud band: white bloom resting on ~2100 up, its top a row of
    # rounded billows (overlapping discs) reaching 2900-3800.
    sy, sx = N / 5300, N / 4000
    band = Image.new("L", (3 * N, N), 0)
    d = ImageDraw.Draw(band)
    base = N - 1 - 2150 * sy
    d.rectangle((0, base - 250 * sy, 3 * N, base), fill=255)
    for _ in range(6):                                          # big lobes, each with smaller puffs on top
        x = rng.uniform(N, 2 * N); r = rng.uniform(300, 650) * sy
        y = N - 1 - rng.uniform(2250, 3200) * sy
        d.ellipse((x - r * 1.5, y - r, x + r * 1.5, y + r), fill=255)
        for _ in range(3):
            rr = r * rng.uniform(0.35, 0.6)
            xx_, yy_ = x + rng.uniform(-1.2, 1.2) * r, y - r * rng.uniform(0.5, 0.9)
            d.ellipse((xx_ - rr * 1.4, yy_ - rr, xx_ + rr * 1.4, yy_ + rr), fill=255)
    b = np.asarray(band.filter(ImageFilter.GaussianBlur(14)), np.float32) / 255   # a stain, soft-edged
    rag = ndimage.gaussian_filter(rng.standard_normal((N, 3 * N)), (22, 40), mode="wrap")
    b = np.clip(b * (0.85 + 0.6 * rag / rag.std()), 0, 1)                 # ragged, uneven bloom
    cloud = np.clip(b[:, :N] + b[:, N:2 * N] + b[:, 2 * N:], 0, 1)
    cloud = cloud * np.clip((up - 2000) / 250, 0, 1)                     # fading out just above the dado
    white = np.array([0.82, 0.84, 0.74]) * (1 + 0.04 * noise(2, ("reflect", "wrap")))[..., None]
    img = img * (1 - cloud[..., None]) + white * cloud[..., None]
    stain = np.clip(noise(60, ("reflect", "wrap")) - 0.8, 0, 1) * (up > 3500)
    img = img * (1 - 0.12 * stain[..., None])
elif kind == "low":
    img = np.array([0.40, 0.46, 0.38]) * (1 + 0.05 * noise(1.0) + 0.10 * noise(20) + 0.08 * noise(90))[..., None]
    damp = np.clip(noise(35) - 0.3, 0, 1)
    img = img * (1 - 0.25 * damp[..., None])
else:
    img = np.array([0.46, 0.50, 0.44]) * (1 + 0.04 * noise(1.0) + 0.06 * noise(40))[..., None]
    veins = Image.new("L", (3 * N, 3 * N), 0)
    d = ImageDraw.Draw(veins)
    for _ in range(22):
        x, y, a = rng.uniform(N, 2 * N), rng.uniform(N, 2 * N), rng.uniform(0, np.pi)
        pts = [(x, y)]
        for _ in range(int(rng.uniform(8, 25))):
            a += rng.normal(0, 0.5); x += 18 * np.cos(a); y += 18 * np.sin(a); pts.append((x, y))
            if rng.random() < 0.15:
                b = a + rng.choice([-1, 1]) * rng.uniform(0.6, 1.2)
                d.line([(x, y), (x + 60 * np.cos(b), y + 60 * np.sin(b))], fill=150, width=2)
        d.line(pts, fill=int(rng.uniform(160, 240)), width=int(rng.uniform(6, 14)))
    v = np.asarray(veins.filter(ImageFilter.GaussianBlur(6)), np.float32) / 255
    v = np.clip(sum(v[i * N:(i + 1) * N, j * N:(j + 1) * N] for i in range(3) for j in range(3)), 0, 1)
    img = img * (1 - 0.55 * v[..., None])
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out)
