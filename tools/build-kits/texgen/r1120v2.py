"""r1120v2.py LIBDIR : ROOM1120 (wardrobe mirror bedroom) materials, matched to RC1120/RC1121
(mansion-a, 2026-10-26).

r1120-floor-chain-v2 : the floor, one period 1350 (x) by 1800 (z) measured on the top-down
    rectification of RC1120 (chains along z every 1350; quatrefoils every 1800 along each chain,
    centres at x 3870 + 1350k, z 9370 + 1800m): cream marble tiles with joints every 675, a chain of
    overlapping pale olive-grey stone circles, a quatrefoil of four dark green ovals in the big
    circle and a pair of smaller circles between quatrefoils. 3072 x 4096 px.
r1120-dado-lens-v2 : the dado (same inlaid lens chain as the dressing room's, RC1120 north wall),
    re-coloured pale cream: r1110-dado-lens-v2's luminance on [196, 188, 156].
"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

Image.MAX_IMAGE_PIXELS = None
LIB = Path(sys.argv[1])


def noise(h, w, sy, sx, seed=0):
    r = np.random.default_rng(seed).standard_normal((h, w)).astype(np.float32)
    fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * np.pi ** 2 * ((sx * fx) ** 2 + (sy * fy) ** 2))
    o = np.real(np.fft.ifft2(np.fft.fft2(r) * g))
    return (o - o.mean()) / (o.std() + 1e-9)


def load(name, size):
    return np.asarray(Image.open(LIB / f"{name}.png").convert("RGB").resize(size, Image.LANCZOS), np.float32)


def save(a, name):
    o = np.clip(a, 0, 255).astype(np.uint8)
    Image.fromarray(o).save(LIB / f"{name}.png")
    print(name, o.shape, o.reshape(-1, 3).mean(0).round(1))


PX, PZ = 1350.0, 1800.0
W, H = 3072, 4096
s = W / PX
yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
X, Z = xx / s, yy / s


def wd(a, c, p):
    d = (a - c) % p
    return np.minimum(d, p - d)


def circ(cx, cz, r):
    return np.hypot(wd(X, cx, PX), wd(Z, cz, PZ)) - r


marble = load("hall-marble-white", (W, H)).mean(2)
marble = (marble - marble.mean()) / marble.std()
ground = np.array([196, 186, 146], np.float32) * (1 + 0.025 * marble[..., None])
cx, qz = 675.0, 450.0                         # quatrefoil centre in the tile
cloud = np.minimum.reduce([circ(cx, qz, 430),
                           circ(cx - 230, qz + 900, 250), circ(cx + 230, qz + 900, 250),
                           circ(cx, qz + 600, 170), circ(cx, qz + 1200, 170)])
cloud = cloud + 22 * noise(H, W, 30, 30, 4)
inside = np.clip(0.5 - cloud / 8, 0, 1)[..., None]
mott = load("r1110-floor-mottled-native-v1", (W, H))
ml = mott.mean(2, keepdims=True); ml = ml / ml.mean()
mott = (1 + 0.6 * (ml - 1)) * np.array([132, 136, 104], np.float32)       # olive grey stone (RC1120)
out = ground * (1 - inside) + mott * inside
out *= (1 - 0.35 * np.clip(1 - np.abs(cloud) / 10, 0, 1))[..., None]
for dx in (-105, 105):                        # four dark green ovals, long along z
    for dz in (-150, 150):
        e = np.hypot(wd(X, cx + dx, PX) / 95, wd(Z, qz + dz, PZ) / 140) - 1
        m = np.clip(-e * 40, 0, 1)[..., None]
        oval = mott * (np.array([56, 66, 54], np.float32) / np.array([132, 136, 104], np.float32))
        out = out * (1 - m) + oval * m
jx = wd(X, 0, PX / 2) * s; jz = wd(Z, 0, PZ / 2) * s
joint = np.maximum(np.clip(1 - jx / 3.5, 0, 1), np.clip(1 - jz / 3.5, 0, 1)) * 0.25
out *= (1 - joint)[..., None]
save(out, "r1120-floor-chain-v2")

d = np.asarray(Image.open(LIB / "r1110-dado-lens-v2.png").convert("RGB"), np.float32)
lum = d.mean(2, keepdims=True) / d.reshape(-1, 3).mean(0).mean()
save(lum * np.array([196, 188, 156], np.float32), "r1120-dado-lens-v2")
