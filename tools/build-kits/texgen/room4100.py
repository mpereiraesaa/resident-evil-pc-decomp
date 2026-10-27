"""room4100.py LIBDIR : ROOM4100's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (each pixel from the first listed camera
that sees it; later cameras' exposure matched to it over their overlap).
Each picture's left is the viewer's left facing the surface.
gh-poster-4100: the DANGER radiation poster on the east wall (x 10008,
  z 6300-4430, y -3870..-2050; cam 0). The HD pack is the Spanish edition
  ("PELIGRO"); this game is the USA one, whose poster reads DANGER (original
  cam 0): the word is taken out over its paper and reset in English.
gh-door-4100: the X-braced plank door (x 10008, z 4080-1860, to -3750;
  cam 0)."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage4/ROOM4100.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage4/RC410{ci}.webp").convert("RGB"), np.float32)
        for ci in cams}


def surface(axis, line, u0, u1, y0, y1, order, W, level):
    """Resample the plane axis=line (axis 0 x, 2 z) over u0..u1 (the other
    horizontal axis, left to right) and y0..y1 (top to bottom) at W px wide."""
    H = max(1, round(W * abs(y1 - y0) / abs(u1 - u0)))
    U, Y = np.meshgrid(np.linspace(u0, u1, W), np.linspace(y0, y1, H))
    P = np.stack([np.full_like(U, line), Y, U], -1) if axis == 0 else np.stack([U, Y, np.full_like(U, line)], -1)
    out, have = np.zeros((H, W, 3), np.float32), np.zeros((H, W), bool)
    ref = None
    for ci in order:
        c = cams[ci]
        basis, o = camera_basis(c), np.array(c["origin"], float)
        q = (P - o) @ basis.T
        u = (q[..., 0] / q[..., 2] * c["fov"] + 160) * 4
        v = (q[..., 1] / q[..., 2] * c["fov"] + 120) * 4
        ok = (q[..., 2] > 0) & (u >= 1) & (u < 1278) & (v >= 1) & (v < 958)
        img = np.zeros((H, W, 3), np.float32)
        img[ok] = arts[ci][v[ok].astype(int), u[ok].astype(int)]
        if ref is not None:
            both = ok & have
            if both.sum() > 200:
                img *= np.median(out[both], 0) / np.maximum(np.median(img[both], 0), 1)
        new = ok & ~have
        out[new] = img[new]
        have |= ok
        ref = ci
    out *= level / max(out[have].mean(), 1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2))


poster = np.asarray(surface(0, 10008, 6300, 4430, -3870, -2050, [0], 1024, 150), np.float32)


def reword(img, box, word, font, cap, width):
    """Take the printed word out of box (x0, y0, x1, y1) over its own paper
    (the paper's tone across it, its grain) and set word centred there at
    cap height cap px, no wider than width px, in the old ink's colour."""
    from PIL import ImageDraw, ImageFont
    x0, y0, x1, y1 = box
    region = img[y0:y1, x0:x1]
    lum = region.mean(2)
    paper = lum > np.percentile(lum, 45)
    ink = region[lum < np.percentile(lum, 6)].mean(0)
    col = np.array([np.median(region[:, i][paper[:, i]], 0) if paper[:, i].any() else region[:, i].mean(0)
                    for i in range(x1 - x0)])
    col = ndimage.gaussian_filter1d(col, 25, axis=0, mode="nearest")    # the paper's tone, not each column's
    # its grain from the clean paper just under the box, mirrored down the box's height
    clean = img[y1:y1 + 40, x0:x1]
    grain = clean - ndimage.gaussian_filter(clean, (6, 6, 0))
    reps = np.concatenate([grain, grain[::-1]] * ((y1 - y0) // 80 + 1))[: y1 - y0]
    fill = col[None, :, :] + reps
    edge = np.minimum.reduce([np.arange(y1 - y0)[:, None] + 0 * np.arange(x1 - x0)[None, :],
                              (y1 - y0 - 1 - np.arange(y1 - y0))[:, None] + 0 * np.arange(x1 - x0)[None, :],
                              0 * np.arange(y1 - y0)[:, None] + np.arange(x1 - x0)[None, :],
                              0 * np.arange(y1 - y0)[:, None] + (x1 - x0 - 1 - np.arange(x1 - x0))[None, :]])
    a = np.clip(edge / 12, 0, 1)[..., None]                      # feathered into the poster round it
    img[y0:y1, x0:x1] = region * (1 - a) + fill * a
    f = ImageFont.truetype(font, int(cap / 0.714))
    mask = Image.new("L", (img.shape[1], img.shape[0]), 0)
    d = ImageDraw.Draw(mask)
    bx = d.textbbox((0, 0), word, font=f)
    if bx[2] - bx[0] > width:                                     # narrower: scale the size down to fit
        f = ImageFont.truetype(font, int(cap / 0.714 * width / (bx[2] - bx[0])))
        bx = d.textbbox((0, 0), word, font=f)
    d.text(((x0 + x1) / 2 - (bx[0] + bx[2]) / 2, (y0 + y1) / 2 - (bx[1] + bx[3]) / 2), word, font=f, fill=255)
    m = np.asarray(mask.filter(ImageFilter.GaussianBlur(1.6)), np.float32)[..., None] / 255 * 0.92
    img[:] = img * (1 - m) + ink * m
    return img


from scipy import ndimage
poster = reword(poster, (165, 70, 870, 275), "DANGER", "/usr/share/fonts/truetype/noto/NotoSans-Condensed.ttf", 170, 640)
Image.fromarray(np.clip(poster, 0, 255).astype(np.uint8)).save(lib / "gh-poster-4100.png")
surface(0, 10008, 4080, 1860, -3750, 0, [0], 1024, 120).save(lib / "gh-door-4100.png")
print("gh-poster-4100 gh-door-4100")

# The crates' faces (cam 0's big labelled crate on the south run, read off
# the art's pixels: the face is seen nearly square). gh-crate-label (1024 x
# 960): four reddish-brown slats in a frame with a stencilled white label
# plate; gh-crate-slats: the same face with the label painted out by the
# slats above it, for the crates' other sides.
art0 = Image.open(B.parent / "assets/hd-backgrounds/Stage4/RC4100.webp").convert("RGB")
W, H = 1024, 960
quad = [(937, 433), (1082, 463), (1080, 598), (937, 592)]
A, b = [], []
for (x, y), (X, Y) in zip([(0, 0), (W, 0), (W, H), (0, H)], quad):
    A += [[x, y, 1, 0, 0, 0, -X * x, -X * y], [0, 0, 0, x, y, 1, -Y * x, -Y * y]]
    b += [X, Y]
coef = np.linalg.solve(np.array(A), np.array(b))
face = np.asarray(art0.transform((W, H), Image.PERSPECTIVE, tuple(coef), Image.BICUBIC), np.float32)
face *= 62 / max(face.mean(), 1)
Image.fromarray(np.clip(face, 0, 255).astype(np.uint8)).filter(ImageFilter.UnsharpMask(3, 50, 2)).save(lib / "gh-crate-label.png")
slats = face.copy()
# The label sits about x 0.12-0.62, y 0.25-0.80 of the face: fill it with the
# plank band just above it (y 0.04-0.25), repeated down.
x0, x1, y0, y1 = int(0.10 * W), int(0.64 * W), int(0.24 * H), int(0.82 * H)
band = slats[int(0.04 * H):y0, x0:x1]
for y in range(y0, y1, band.shape[0]):
    h = min(band.shape[0], y1 - y)
    slats[y:y + h, x0:x1] = band[:h]
Image.fromarray(np.clip(slats, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.6)).save(lib / "gh-crate-slats.png")
print("gh-crate-label gh-crate-slats")
