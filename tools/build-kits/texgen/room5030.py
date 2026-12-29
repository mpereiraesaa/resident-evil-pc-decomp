"""room5030.py LIBDIR : ROOM5030's one-of-a-kind pictures, resampled from the
HD art onto each surface's plane (picture left is the viewer's left).
gh-labdoor-5030: the metal door at the landing's east end (north wall z
  6750, x 25800-28340, to -4300; cam 0).
gh-double-5030: the double door to the visual data room (south wall z
  15858, x 10997-8234, to -3450; cam 3).
gh-roomsign-5030: the lit blue sign over it (x 9979-8964, -4130..-3830): a
  few art pixels in cam 3, so drawn: a pale frame round a glowing blue panel.
gh-plate-5030: the VISUAL DATA ROOM plate beside the double door, drawn in
  the USA original's wording and layout (original cam 4: a copper backing
  with corner screws, a brushed steel label, engraved capitals); the HD
  pack is the Spanish edition ("SALA DE DATOS VISUALES").
gh-stencil-5030: the worn white "XD-R / B.2" stencil on the walkway's west
  wall (x 14778, z 10700-14100), a wall texture (see stencil_texture), each
  line fitted to the box
  cam 2 measures it in (onz.py): XD at z 10950-12100, -4760..-3830; B.2 at
  z 11420-13850, -3690..-2100 (the art's gap kept between them).
gh-deskphone-5030: the desk phone seen from above (cam 5 sees it a few
  dozen pixels wide), drawn: a pale grey body, the dark handset across its
  cradle, a 3 x 4 keypad."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

lib = Path(sys.argv[1])
B = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(B / "room3d-publication/31/tools"))
from room3d_preview import camera_basis
from survey_room3d import survey
cams = {c["index"]: c for c in survey(B.parent / "assets/USA/Stage5/ROOM5030.RDT")["cameras"]}
arts = {ci: np.asarray(Image.open(B.parent / f"assets/hd-backgrounds/Stage5/RC503{ci:X}.webp").convert("RGB"), np.float32)
        for ci in cams if (B.parent / f"assets/hd-backgrounds/Stage5/RC503{ci:X}.webp").exists()}   # cam 7 (the phone close-up) has no HD art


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
        uu, vv = u[ok] - 0.5, v[ok] - 0.5                  # bilinear: the close-ups are enlarged
        u0, v0 = np.floor(uu).astype(int), np.floor(vv).astype(int)
        fu, fv = (uu - u0)[:, None], (vv - v0)[:, None]
        a = arts[ci]
        img[ok] = ((a[v0, u0] * (1 - fu) + a[v0, u0 + 1] * fu) * (1 - fv)
                   + (a[v0 + 1, u0] * (1 - fu) + a[v0 + 1, u0 + 1] * fu) * fv)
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



surface(2, 6750, 25800, 28340, -4300, 0, [0], 1024, 80).save(lib / "gh-labdoor-5030.png")
surface(2, 15858, 10997, 8234, -3450, 0, [3], 1024, 80).save(lib / "gh-double-5030.png")
def room_sign(W=1024, H=302):
    yy, xx = np.mgrid[0:H, 0:W].astype(np.float32)
    img = np.empty((H, W, 3), np.float32)
    img[:] = (176, 178, 184)                                          # the pale steel frame
    edge = np.minimum(np.minimum(xx, W - 1 - xx), np.minimum(yy, H - 1 - yy))
    img *= np.clip(0.8 + edge / 60, 0.8, 1.0)[..., None]
    b = 0.11 * H
    inner = (xx > b) & (xx < W - b) & (yy > b) & (yy < H - b)
    t = np.clip(((xx - W / 2) / (W / 2 - b)) ** 2 * 0.5 + ((yy - H / 2) / (H / 2 - b)) ** 2 * 0.5, 0, 1)
    blue = np.stack([70 + 60 * (1 - t), 120 + 70 * (1 - t), 220 + 30 * (1 - t)], -1)   # brightest at the centre
    img[inner] = blue[inner]
    seat = ~inner & (xx > b - 8) & (xx < W - b + 8) & (yy > b - 8) & (yy < H - b + 8)
    img[seat] *= 0.5
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2))


room_sign().save(lib / "gh-roomsign-5030.png")


def data_plate(W=1440, H=400):
    from PIL import ImageDraw, ImageFont
    from scipy import ndimage
    g = np.random.default_rng(5034)
    k = 2
    w, h = W * k, H * k
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    img = np.empty((h, w, 3), np.float32)
    img[:] = np.array([104, 46, 24]) * (0.85 + 0.25 * (1 - yy / h))[..., None]          # dark copper, lit from above
    img *= (1 + 0.08 * ndimage.gaussian_filter(g.standard_normal((h, w)), 20) * 3)[..., None]
    lx0, lx1, ly0, ly1 = 0.18 * w, 0.92 * w, 0.22 * h, 0.80 * h
    lab = (xx > lx0) & (xx < lx1) & (yy > ly0) & (yy < ly1)
    brush = ndimage.gaussian_filter(g.standard_normal((h, w)), (0.6, 40))              # horizontal brushing
    steel = np.array([186, 188, 192]) * (1 + 0.5 * brush / brush.std() * 0.12 + 0.10 * (0.5 - (xx - lx0) / (lx1 - lx0)))[..., None]
    img[lab] = steel[lab]
    im = Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))
    d = ImageDraw.Draw(im)
    d.rectangle((lx0, ly0, lx1, ly1), outline=(70, 70, 72), width=3 * k)
    for x, y in ((0.05 * w, 0.12 * h), (0.95 * w, 0.12 * h), (0.05 * w, 0.88 * h), (0.95 * w, 0.88 * h)):
        d.ellipse((x - 9 * k, y - 9 * k, x + 9 * k, y + 9 * k), fill=(90, 50, 28), outline=(60, 30, 16))
    f = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSans-CondensedBold.ttf", int((ly1 - ly0) * 0.62 / 0.714))
    t = "VISUAL DATA ROOM"
    bx = d.textbbox((0, 0), t, font=f)
    if bx[2] - bx[0] > (lx1 - lx0) * 0.92:
        f = ImageFont.truetype(f.path, int(f.size * (lx1 - lx0) * 0.92 / (bx[2] - bx[0])))
        bx = d.textbbox((0, 0), t, font=f)
    tx = (lx0 + lx1) / 2 - (bx[0] + bx[2]) / 2
    ty = (ly0 + ly1) / 2 - (bx[1] + bx[3]) / 2
    d.text((tx, ty + 3 * k), t, font=f, fill=(225, 226, 230))                          # the engraving's lit lower lip
    d.text((tx, ty), t, font=f, fill=(78, 78, 82))
    im = im.filter(ImageFilter.GaussianBlur(k * 0.5)).resize((W, H), Image.LANCZOS)
    return Image.fromarray((np.asarray(im, np.float32) * 0.72).astype(np.uint8))   # pictures render 1.42x (stencil5010.py)


data_plate().save(lib / "gh-plate-5030.png")
def stencil_texture(Z0, Z1, lines, tile=(2660, 6000), gain=0.55, N=4096):
    """gh-stencil-5030 as a wall texture, not a picture: one repeat covers
    z Z0..Z1 by the full 6000 height, so a plain wall band over it (an
    exemplar with tile [Z1 - Z0, 6000], gain 1) is lit in the wall's own
    cells; a picture leaf is one quad, lit at its four corners, and read
    0.7-1.1x the wall round it. Each column holds the world z the band's UV
    gives it (u = z / (Z1 - Z0)), the wall's lab-formwork at that z and
    height (at the exemplar's gain), and the letters painted there.
    lines: (text, z0, z1, top, bottom, level), each fitted to its box."""
    from PIL import ImageDraw, ImageFont
    from scipy import ndimage
    g = np.random.default_rng(5032)
    span = Z1 - Z0
    tex = np.asarray(Image.open(lib / "lab-formwork.png").convert("RGB"), np.float32) * gain
    n = tex.shape[0]
    u = (np.arange(N) + 0.5) / N
    k0 = np.floor(Z0 / span)
    z = span * (k0 + u)
    z = np.where(z < Z0, z + span, z)                                   # the column's world z inside Z0..Z1
    y = -(np.arange(N) + 0.5) / N * tile[1]                             # row 0 = the floor (stored as walls are)
    cols = ((z / tile[0]) % 1 * n).astype(int) % n
    rows = ((-y / tile[1]) % 1 * n).astype(int) % n
    wall = tex[rows[:, None], cols[None, :]]
    ink = np.zeros((N, N), np.float32)
    font = ImageFont.truetype("/usr/share/fonts/truetype/noto/NotoSansDisplay-ExtraCondensedBold.ttf", 400)
    zpx = lambda zz: np.interp(zz, z[np.argsort(z)], np.arange(N)[np.argsort(z)])
    for text, z0, z1, top, bottom, level in lines:
        probe = Image.new("L", (4000, 800), 0)
        d = ImageDraw.Draw(probe)
        bx = d.textbbox((0, 0), text, font=font)
        d.text((-bx[0], -bx[1]), text, font=font, fill=255)
        glyphs = probe.crop((0, 0, bx[2] - bx[0], bx[3] - bx[1]))
        r0, r1 = round(-bottom / tile[1] * N), round(-top / tile[1] * N)   # floor-up rows: the glyphs flip upright below
        w, h = max(1, round((z1 - z0) / span * N)), r1 - r0
        gl = np.asarray(glyphs.resize((w, h), Image.LANCZOS), np.float32)[::-1] / 255 * level / 255
        c0 = int(round(zpx(z0)))
        cols_ = (np.arange(w) + c0) % N
        ink[r0:r1, cols_] = np.maximum(ink[r0:r1, cols_], gl)
    ink = ndimage.gaussian_filter(ink, (1.2, 2.0))
    wear = ndimage.gaussian_filter(g.standard_normal((N, N)), (90, 160))
    wear = np.clip(0.85 + 0.15 * wear / wear.std(), 0.55, 1.0)
    fine = ndimage.gaussian_filter(g.standard_normal((N, N)), 3)
    wear *= np.clip(1 + 0.06 * fine / fine.std(), 0.8, 1.1)
    flecks = ndimage.gaussian_filter(g.standard_normal((N, N)), 1.2)
    wear *= np.clip(1.0 - (flecks / flecks.std() - 2.6), 0, 1)
    a = (ink * 0.82 * wear)[..., None]
    lum = wall.mean(-1, keepdims=True)
    paint = np.array([150, 150, 145], np.float32) * (0.75 + 0.25 * lum / lum.mean())   # the art's pale grey paint, at wall gain
    out = wall * (1 - a) + paint * a
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


stencil_texture(10700, 14100, [("XD", 10950, 12100, -4760, -3830, 255),
                               ("-R", 12160, 12900, -4760, -3830, 45),            # worn almost away, as the art
                               ("B.2", 11420, 13850, -3690, -2100, 255)]).save(lib / "gh-stencil-5030.png")
def desk_phone(N=1024):
    from PIL import ImageDraw
    from scipy import ndimage
    k = 2
    M = N * k
    im = Image.new("RGB", (M, M), (150, 151, 148))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((0.04 * M, 0.04 * M, 0.96 * M, 0.96 * M), radius=0.12 * M, fill=(176, 177, 173), outline=(110, 110, 108), width=6 * k)
    d.rounded_rectangle((0.08 * M, 0.10 * M, 0.92 * M, 0.40 * M), radius=0.08 * M, fill=(132, 133, 130))      # the cradle
    d.rounded_rectangle((0.06 * M, 0.12 * M, 0.94 * M, 0.36 * M), radius=0.10 * M, fill=(64, 65, 66))         # the handset
    d.rounded_rectangle((0.28 * M, 0.17 * M, 0.72 * M, 0.31 * M), radius=0.05 * M, fill=(78, 79, 80))         # its grip
    d.rounded_rectangle((0.56 * M, 0.47 * M, 0.88 * M, 0.56 * M), radius=0.02 * M, fill=(58, 70, 62))         # the display
    for r in range(4):
        for c in range(3):
            x, y = 0.14 * M + c * 0.12 * M, 0.46 * M + r * 0.115 * M
            d.rounded_rectangle((x, y, x + 0.09 * M, y + 0.08 * M), radius=0.015 * M, fill=(54, 55, 56), outline=(36, 36, 37), width=2 * k)
    a = np.asarray(im.filter(ImageFilter.GaussianBlur(k)).resize((N, N), Image.LANCZOS), np.float32)
    g = np.random.default_rng(5035)
    a *= (1 + 0.03 * ndimage.gaussian_filter(g.standard_normal((N, N)), 30) * 3)[..., None]
    return Image.fromarray(np.clip(a * 0.70, 0, 255).astype(np.uint8))               # pictures render 1.42x


desk_phone().save(lib / "gh-deskphone-5030.png")
print("gh-labdoor-5030 gh-double-5030 gh-roomsign-5030 gh-plate-5030 gh-stencil-5030 gh-deskphone-5030")
