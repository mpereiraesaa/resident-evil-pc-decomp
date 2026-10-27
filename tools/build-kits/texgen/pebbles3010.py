"""pebbles3010.py OUT : ROOM3010's drained basin bed (cam 0, the ladder's
foot): flat angular shards of pale layered slate 160-420 across and small
rounded pebbles 40-110 across lying apart on a bed of dark brown-grey grit
and fine gravel, about half of it bare. One repeat 2400 x 2400 at 4096 px,
seamless (every piece wraps). Each shard is a tilted slab with worn bevelled
edges and fine bedding lines, each pebble a dome; both lit from the top
left, with a contact shadow on the bed."""
import sys
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage

out = sys.argv[1]
N, UNITS = 4096, 2400.0
rng = np.random.default_rng(3012)
px = N / UNITS


def noise(sig, shape=(N, N)):
    n = ndimage.gaussian_filter(rng.standard_normal(shape).astype(np.float32), sig, mode="wrap")
    return n / (n.std() + 1e-6)


height = np.zeros((N, N), np.float32)
albedo = np.zeros((N, N, 3), np.float32)
cover = np.zeros((N, N), bool)
placed = []                                  # (x, y, radius) in px, for spacing


def free(x, y, r, gap):
    for (qx, qy, qr) in placed:
        dx = min(abs(x - qx), N - abs(x - qx))
        dy = min(abs(y - qy), N - abs(y - qy))
        if dx * dx + dy * dy < (r + qr + gap) ** 2:
            return False
    return True


def stamp(cx, cy, h, colour):
    """Composite a local height patch h (0 outside) with its colour at (cx, cy), wrapping."""
    r = h.shape[0] // 2
    rows = (np.arange(-r, r + 1) + int(cy)) % N
    cols = (np.arange(-r, r + 1) + int(cx)) % N
    sub = np.ix_(rows, cols)
    take = (h > 0) & (h + 1 > height[sub])
    height[sub] = np.where(take, h + 1, height[sub])
    albedo[sub] = np.where(take[..., None], colour, albedo[sub])
    cover[sub] |= take


def shard(cx, cy, size):
    r = int(size / 2) + 4
    k = rng.integers(5, 8)
    ang = np.sort(rng.uniform(0, 2 * np.pi, k))
    rad = size / 2 * rng.uniform(0.6, 1.0, k)
    stretch = rng.uniform(0.55, 1.0)
    rot = rng.uniform(0, np.pi)
    pts = []
    for a, d in zip(ang, rad):
        x, y = np.cos(a) * d, np.sin(a) * d * stretch
        pts.append((r + x * np.cos(rot) - y * np.sin(rot), r + x * np.sin(rot) + y * np.cos(rot)))
    m = Image.new("L", (2 * r + 1, 2 * r + 1), 0)
    ImageDraw.Draw(m).polygon(pts, fill=255)
    mask = np.asarray(m) > 0
    dist = ndimage.distance_transform_edt(mask)
    ys, xs = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    tilt = rng.normal(0, 0.05, 2)
    bevel = np.clip(dist / (size * 0.08), 0, 1) ** 0.7
    h = np.where(mask, (size * 0.10) * bevel + xs * tilt[0] + ys * tilt[1] + size * 0.15, 0)
    h = np.where(mask, np.maximum(h, 0.5), 0)
    # Fine bedding lines across the slab, and per-shard tone.
    direction = rng.uniform(0, np.pi)
    u = xs * np.cos(direction) + ys * np.sin(direction)
    lines = 0.06 * np.sin(u / rng.uniform(5, 11) + rng.uniform(0, 6)) * (rng.standard_normal(u.shape) * 0.3 + 1)
    base = rng.uniform(0.26, 0.42)
    colour = (base * (1 + lines))[..., None] * np.array([1.0, 1.0, 0.97], np.float32)
    stamp(cx, cy, h, colour)


def pebble(cx, cy, size):
    a = size / 2
    b = a * rng.uniform(0.6, 0.95)
    r = int(a) + 3
    ys, xs = np.mgrid[-r:r + 1, -r:r + 1].astype(np.float32)
    rot = rng.uniform(0, np.pi)
    u = (xs * np.cos(rot) + ys * np.sin(rot)) / a
    v = (-xs * np.sin(rot) + ys * np.cos(rot)) / b
    q = u * u + v * v
    h = np.where(q < 1, np.sqrt(np.clip(1 - q, 0, 1)) * b * 0.9 + 0.5, 0)
    base = rng.uniform(0.30, 0.50)
    colour = np.full(h.shape + (3,), base, np.float32) * np.array([1.0, 0.99, 0.96], np.float32)
    stamp(cx, cy, h, colour)


def scatter(fn, count, lo, hi, gap, tries=40):
    for _ in range(count):
        for _ in range(tries):
            size = rng.uniform(lo, hi) * px
            x, y = rng.uniform(0, N), rng.uniform(0, N)
            if free(x, y, size / 2, gap * px):
                placed.append((x, y, size / 2))
                fn(x, y, size)
                break


scatter(shard, 90, 160, 420, 10)
for _ in range(6):             # interleaved, so the small ones do not ring the big ones
    scatter(pebble, 90, 60, 110, 4)
    scatter(pebble, 200, 30, 60, 2)

# The bed: dark brown-grey grit with fine gravel grains.
bed = 0.12 + 0.03 * noise(1.0) + 0.025 * noise(5) + 0.03 * noise(40)
grain = np.clip(noise(1.6) - 1.0, 0, None)
bed += 0.12 * grain
BED = np.array([1.0, 0.93, 0.84], np.float32)

LIGHT = np.array([-0.45, -0.55, 0.70], np.float32)
LIGHT /= np.linalg.norm(LIGHT)
hs = ndimage.gaussian_filter(height, 0.8, mode="wrap")
gy, gx = np.gradient(hs)
nrm = np.stack([-gx, -gy, np.ones_like(gx)], -1)
nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
shade = 0.5 + 0.7 * np.clip(nrm @ LIGHT, 0, 1)
speck = 0.05 * noise(0.7)
piece = albedo * (shade * (1 + speck))[..., None]
# Contact shadow: the bed darkens round each piece, more toward the bottom right.
shadow = ndimage.gaussian_filter(np.roll(height, (10, 10), (0, 1)), 8, mode="wrap")
ao = 1 - 0.6 * np.clip(shadow / 20, 0, 1)
bedc = BED[None, None] * (bed * ao)[..., None]
img = np.where(cover[..., None], piece, bedc)
Image.fromarray(np.clip(img * 255, 0, 255).astype(np.uint8)).save(out)
print(out, int(cover.mean() * 100), "% covered")
