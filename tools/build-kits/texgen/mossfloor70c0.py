"""mossfloor70c0.py OUT : the ruined passage's floor behind ROOM70C0 (cams 4,
6, 7): dark earth and grit grown over with moss and clustered small ivy
leaves, olive to yellow-green where the light catches them. For tile 2000:
4096 px, wraps both ways (leaves drawn across the seams)."""
import math
import sys
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
from scipy import ndimage

out = sys.argv[1]
rng = np.random.default_rng(7015)
N = 4096
# the earth: dark brown-black with grit
g1 = ndimage.gaussian_filter(rng.standard_normal((N, N)), 1.2, mode="wrap")
g2 = ndimage.gaussian_filter(rng.standard_normal((N, N)), 18, mode="wrap")
earth = np.array([34, 28, 20], np.float32) * (1 + 0.18 * g1[..., None] / g1.std() + 0.15 * g2[..., None] / g2.std())
# moss: soft yellow-olive fuzz where a large-scale field is high
field = ndimage.gaussian_filter(rng.standard_normal((N, N)), 140, mode="wrap")
field /= field.std()
fuzz = ndimage.gaussian_filter(rng.standard_normal((N, N)), 2.0, mode="wrap")
moss_a = np.clip((field - 0.2) * 0.9, 0, 0.85) * np.clip(0.6 + 0.6 * fuzz / fuzz.std(), 0, 1)
moss = np.array([62, 66, 26], np.float32) * (1 + 0.3 * fuzz[..., None] / fuzz.std())
img = earth * (1 - moss_a[..., None]) + moss * moss_a[..., None]
# ivy leaves in clusters, denser where the moss is
leaves = Image.new("RGBA", (N, N), (0, 0, 0, 0))
d = ImageDraw.Draw(leaves)
centres = []
while len(centres) < 260:
    x, y = rng.uniform(0, N, 2)
    if field[int(y), int(x)] > -0.6 or rng.random() < 0.15:
        centres.append((x, y))
for cx, cy in centres:
    for _ in range(rng.integers(12, 40)):
        x, y = cx + rng.normal(0, 60), cy + rng.normal(0, 60)
        L = rng.uniform(26, 52)
        a = rng.uniform(0, 2 * math.pi)
        tone = rng.uniform(0.55, 1.15)
        col = tuple(int(c * tone) for c in rng.choice([[58, 78, 30], [76, 92, 34], [44, 60, 26], [92, 100, 40]]))
        for dx in (-N, 0, N):
            for dy in (-N, 0, N):
                px, py = x + dx, y + dy
                if -80 < px < N + 80 and -80 < py < N + 80:
                    for k in range(3):             # a three-lobed ivy leaf: rounded lobes
                        b = a + (k - 1) * 0.95
                        r = L * (1.0 if k == 1 else 0.72)
                        ex, ey = px + 0.5 * r * math.cos(b), py + 0.5 * r * math.sin(b)
                        d.polygon([(ex + 0.52 * r * math.cos(t) * math.cos(b) - 0.36 * r * math.sin(t) * math.sin(b),
                                    ey + 0.52 * r * math.cos(t) * math.sin(b) + 0.36 * r * math.sin(t) * math.cos(b))
                                   for t in np.linspace(0, 2 * math.pi, 14)], fill=col + (255,))
                    d.line([(px, py), (px + L * 0.8 * math.cos(a), py + L * 0.8 * math.sin(a))],
                           fill=(30, 36, 18, 255), width=2)
la = np.asarray(leaves.filter(ImageFilter.GaussianBlur(0.7)), np.float32)
alpha = la[..., 3:4] / 255
shadow = ndimage.gaussian_filter(la[..., 3], 6, mode="wrap")[..., None] / 255
img = img * (1 - 0.45 * np.roll(shadow, (8, 8), axis=(0, 1)))
img = img * (1 - alpha) + la[..., :3] * alpha
Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).save(out)
print(out)
