"""cage5100.py LIBDIR : lab-cage-store, lab-cage-roof and lab-cage-pale (ROOM5150's
pale steel lift cage: thicker pale wire, 20 diamonds a tile), ROOM5100's steel
cages as the original shows them (RC5100-5107): thin pale chain-link wire,
diamonds about 180 across, with the dark store behind it seen through the
mesh (shelves of red-brown and amber boxes, out of focus), and the cage
roof the same wire over darkness. lab-mesh's thick bars over black read as a
solid orange lattice in Codex's lit review; the room renderer has no texel
alpha, so the store behind is painted into the tile.

A 4096 tile spans 2400 room units (13 diamonds, a frame post at its edge).
Everything wraps. Library wall textures are stored upside down, so the
store (boxes standing on shelves) is drawn upright and flipped at the end."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

N = 4096
lib = Path(sys.argv[1])
rng = np.random.default_rng(5100)


def store():
    im = Image.new("RGB", (N, N), (22, 14, 10))
    d = ImageDraw.Draw(im)
    shelf = N // 4                                   # a shelf every 600 units
    palette = [(120, 60, 30), (92, 42, 24), (150, 92, 46), (62, 36, 24), (170, 112, 58), (110, 74, 44)]
    for row in range(4):
        y_shelf = (row + 1) * shelf - 40
        x = rng.integers(0, 200)
        while x < N + 400:
            w = int(rng.integers(140, 520))
            h = int(rng.integers(160, shelf - 120))
            c = np.array(palette[rng.integers(len(palette))]) * rng.uniform(0.45, 1.0)
            for dx in (-N, 0, N):                     # wrap round the tile's edge
                d.rectangle((x + dx, y_shelf - h, x + dx + w, y_shelf), fill=tuple(int(v) for v in c))
                d.rectangle((x + dx, y_shelf - h, x + dx + w, y_shelf - h + 18), fill=tuple(int(v * 1.25) for v in c))
            x += w + int(rng.integers(20, 160))
        for dy in (-N, 0, N):                         # the shelf board and its lit lip
            d.rectangle((0, y_shelf + dy, N, y_shelf + 40 + dy), fill=(48, 30, 20))
            d.rectangle((0, y_shelf + dy, N, y_shelf + 8 + dy), fill=(120, 80, 46))
    for x in (N // 2 - 30,):                          # the racks' uprights
        d.rectangle((x, 0, x + 60, N), fill=(40, 26, 18))
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(7)), np.float32)
    # falloff into the dark at the top and bottom of each shelf bay, as the art's
    yy = np.arange(N)[:, None] % shelf / shelf
    a *= (0.55 + 0.45 * np.sin(np.pi * yy) ** 0.6)[..., None]
    return a


def wire(base, colour, diamonds=13, w=9.0):
    P = N / diamonds
    y, x = np.mgrid[0:N, 0:N].astype(np.float32)
    best = np.zeros((N, N), np.float32)
    for s in (x + y, x - y):                          # the nearer of the two wire families
        t = np.mod(s, P)
        best = np.maximum(best, np.abs(t - P / 2))
    dist = (P / 2 - best) / np.sqrt(2)                # pixels from the nearest wire's centre line
    cover = np.clip((w - dist) / 2.0, 0, 1)
    shade = np.clip(1 - (dist / w) ** 2, 0, 1) * 0.55 + 0.45      # a round wire's highlight
    out = base * (1 - cover[..., None]) + (np.array(colour, np.float32) * shade[..., None]) * cover[..., None]
    # the cage frame: a post at the tile's edge and a rail along its top
    post = (np.minimum(x, N - x) < 26) | (np.minimum(y, N - y) < 22)
    out[post] = np.array(colour, np.float32) * 0.62
    return out


cage = wire(store(), (214, 150, 86))
Image.fromarray(np.clip(cage[::-1], 0, 255).astype(np.uint8)).save(lib / "lab-cage-store.png")
roof = wire(np.full((N, N, 3), 10, np.float32), (180, 124, 72))
Image.fromarray(np.clip(roof, 0, 255).astype(np.uint8)).save(lib / "lab-cage-roof.png")
pale = wire(np.full((N, N, 3), 8, np.float32), (196, 190, 172), diamonds=20, w=11.0)   # ROOM5150's pale steel cage
Image.fromarray(np.clip(pale, 0, 255).astype(np.uint8)).save(lib / "lab-cage-pale.png")
print("lab-cage-store", cage.reshape(-1, 3).mean(0).round(1), "lab-cage-roof", roof.reshape(-1, 3).mean(0).round(1))
