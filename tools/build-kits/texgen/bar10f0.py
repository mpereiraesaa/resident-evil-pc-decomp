"""bar10f0.py LIBDIR [which...] : library materials for ROOM10F0 (the bar), made from
existing library textures re-coloured and re-stained to match the HD art (RC10F0-7).

bar-plaster-10f0  : the walls (RC10F5, RC10F0): grey-olive lime plaster with big soft damp
                    blotches and vertical water streaks (the art: ~48/44/28 in the room's
                    shade, ~110/112/92 where a lamp lights it). Base: corridor-plaster-green's
                    trowel grain, re-coloured grey-olive; blotches from the decay pattern of
                    r1120-plaster-decay-v3, blurred and softened; streaks from wrapped noise.
bar-tiles-10f0    : the passage floor (RC10F3): cream-beige square tiles, dark joints, rust-red
                    stains. tiles-grimy-71c0 re-coloured warm, with rust spots.
bar-stucco-10f0   : the passage's west wall (RC10F3/4): rough warm brown-cream stucco with large
                    darker patches. courtyard-render's lumps re-coloured, blotched.
Every operation wraps, so the 4096 tiles stay seamless."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image

LIB = Path(sys.argv[1])
WHICH = set(sys.argv[2:]) or {"plaster", "tiles", "stucco"}
rng = np.random.default_rng(10)
Image.MAX_IMAGE_PIXELS = None


def load(name):
    return np.asarray(Image.open(LIB / f"{name}.png").convert("RGB"), np.float32)


def blur(a, sigma):
    """Wrapped gaussian blur by FFT (a: HxW or HxWxC)."""
    h, w = a.shape[:2]
    fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * (np.pi * sigma) ** 2 * (fx ** 2 + fy ** 2))
    if a.ndim == 2:
        return np.real(np.fft.ifft2(np.fft.fft2(a) * g))
    return np.stack([np.real(np.fft.ifft2(np.fft.fft2(a[..., c]) * g)) for c in range(a.shape[2])], -1)


def noise(h, w, sigma_y, sigma_x):
    """Wrapped smooth noise, anisotropic (streaks when sigma_y >> sigma_x), unit std."""
    n = rng.standard_normal((h, w)).astype(np.float32)
    fy = np.fft.fftfreq(h)[:, None]; fx = np.fft.fftfreq(w)[None, :]
    g = np.exp(-2 * np.pi ** 2 * ((sigma_x * fx) ** 2 + (sigma_y * fy) ** 2))
    r = np.real(np.fft.ifft2(np.fft.fft2(n) * g))
    return (r - r.mean()) / r.std()


def save(a, name):
    out = np.clip(a, 0, 255).astype(np.uint8)
    Image.fromarray(out).save(LIB / f"{name}.png")
    print(name, out.reshape(-1, 3).mean(0).round(1))


if "plaster" in WHICH:
    base = load("corridor-plaster-green")
    lum = base.mean(2); grain = (lum - blur(lum, 60)) / 255.0          # the trowel grain only
    h, w = lum.shape
    decay = load("r1120-plaster-decay-v3-candidate").mean(2)
    blot = blur(decay, 45); blot = (blot - blot.mean()) / blot.std()     # the decay's patches, softened
    big = noise(h, w, 500, 500)                                         # large soft damp areas
    streak = noise(h, w, 1100, 110)                                        # vertical water streaks
    stain = np.clip(0.40 * np.clip(-blot - 0.3, 0, None) + 0.45 * np.clip(big, 0, None) + 0.35 * np.clip(streak - 0.5, 0, None), 0, 2.2)
    stain = stain / stain.max()
    ground = np.array([114, 114, 96], np.float32)                       # lit grey-olive plaster
    damp = np.array([82, 78, 57], np.float32)                           # darker olive-brown stains
    t = stain[..., None]
    out = ground * (1 - t) + damp * t
    out = out * (1 + 0.55 * grain[..., None])
    out += 6 * noise(h, w, 3, 3)[..., None]                             # fine speckle
    save(out, "bar-plaster-10f0")

if "tiles" in WHICH:
    base = load("tiles-grimy-71c0")
    h, w = base.shape[:2]
    lum = base.mean(2)
    cream = np.array([184, 170, 140], np.float32) / 200.0
    out = lum[..., None] * cream
    rust = np.clip(noise(h, w, 40, 40) - 1.6, 0, None) * np.clip(noise(h, w, 300, 300) + 0.3, 0, None)
    rust = np.clip(rust / (rust.max() + 1e-6) * 2.5, 0, 1)[..., None]
    out = out * (1 - rust) + np.array([120, 58, 34], np.float32) * rust
    grime = np.clip(noise(h, w, 250, 250), -1, 1)[..., None]
    out *= 1 - 0.10 * grime
    save(out, "bar-tiles-10f0")

if "stucco" in WHICH:
    base = load("courtyard-render")
    h, w = base.shape[:2]
    lum = base.mean(2); lump = (lum - lum.mean()) / lum.std()
    ground = np.array([150, 128, 96], np.float32)
    patch = np.clip(noise(h, w, 600, 600), 0, None)[..., None]
    lump = blur(lump, 6); lump = (lump - lump.mean()) / lump.std()
    out = ground * (1 + 0.12 * lump[..., None]) * (1 - 0.16 * patch)
    out += 5 * noise(h, w, 2.5, 2.5)[..., None]
    save(out, "bar-stucco-10f0")

if "counter" in WHICH:
    # bar-counter-10f0 : the bar counter's front (RC10F6/1): vertical boards ~260 wide in two
    # alternating tones, a warm mid walnut and a darker brown, thin dark joints between them.
    # mahogany-warm's grain turned upright; 8 boards across the 4096 tile (tile = 2080 units).
    base = load("mahogany-warm")
    if base.shape[0] != 4096:
        base = np.asarray(Image.fromarray(base.astype(np.uint8)).resize((4096, 4096)), np.float32)
    lum = base.mean(2)
    gy = np.abs(np.diff(lum, axis=0)).mean(); gx = np.abs(np.diff(lum, axis=1)).mean()
    if gx < gy:                       # grain runs along x: turn it to run up the boards
        lum = lum.T
    grain = (lum - blur(lum, 80)) / 40.0
    h, w = lum.shape
    boards = 8
    col = (np.arange(w) * boards // w)
    tone = np.where(col % 2 == 0, 1.0, 0.7)[None, :] * (1 + 0.08 * rng.standard_normal(boards)[col][None, :])
    warm = np.array([128, 84, 52], np.float32)
    out = warm * tone[..., None] * (1 + 0.35 * grain[..., None])
    edge = np.minimum(np.arange(w) % (w // boards), (w // boards) - np.arange(w) % (w // boards))
    out *= np.where(edge < 6, 0.45, 1.0)[None, :, None]
    save(out, "bar-counter-10f0")
