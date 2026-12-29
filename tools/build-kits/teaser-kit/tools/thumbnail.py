#!/usr/bin/env python3
"""YouTube thumbnail (1280x720 JPEG): main hall (modern camera) | modern aim at a zombie,
split by a slanted red edge, title + OPEN SOURCE badge."""
from pathlib import Path
from PIL import Image, ImageDraw, ImageEnhance, ImageFilter, ImageFont

Y = Path(__file__).resolve().parents[1] / "youtube"
F = "/usr/share/fonts/truetype/noto/"
W, H = 1280, 720


def fit(img, w, h, cx=0.5, cy=0.5, zoom=1.0):
    s = max(w / img.width, h / img.height) * zoom
    im = img.resize((round(img.width * s), round(img.height * s)), Image.LANCZOS)
    x = int((im.width - w) * cx); y = int((im.height - h) * cy)
    return im.crop((x, y, x + w, y + h))


def text(d, xy, s, font, fill, stroke=6, sfill=(0, 0, 0)):
    d.text(xy, s, font=font, fill=fill, stroke_width=stroke, stroke_fill=sfill)


def main():
    hall = Image.open(Y / "src-hall.png").convert("RGB")
    aim = Image.open(Y / "src-aim.png").convert("RGB")
    left = fit(hall, W, H, cx=0.42, cy=0.55, zoom=1.08)
    left = ImageEnhance.Contrast(left).enhance(1.12)
    right = fit(aim, 620, H, cx=0.47, cy=0.45, zoom=1.35)
    right = ImageEnhance.Brightness(right).enhance(1.55)
    right = ImageEnhance.Contrast(right).enhance(1.15)

    canvas = left.copy()
    # Right panel on a slanted edge.
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    md.polygon([(760, 0), (W, 0), (W, H), (640, H)], fill=255)
    panel = Image.new("RGB", (W, H)); panel.paste(right, (W - 620, 0))
    canvas.paste(panel, (0, 0), mask)
    d = ImageDraw.Draw(canvas)
    d.line([(760, 0), (640, H)], fill=(190, 12, 12), width=10)

    # Bottom gradient for the title.
    grad = Image.new("L", (1, H))
    for y in range(H):
        grad.putpixel((0, y), int(255 * max(0.0, (y - 330) / (H - 330)) ** 1.3 * 0.92))
    shade = Image.new("RGB", (W, H), (0, 0, 0))
    canvas = Image.composite(shade, canvas, grad.resize((W, H)))
    vign = Image.new("L", (W, H), 0)
    ImageDraw.Draw(vign).ellipse((-260, -200, W + 260, H + 260), fill=255)
    vign = vign.filter(ImageFilter.GaussianBlur(120))
    canvas = Image.composite(canvas, Image.new("RGB", (W, H)), vign)
    d = ImageDraw.Draw(canvas)

    t1 = ImageFont.truetype(F + "NotoSansDisplay-Black.ttf", 112)
    t2 = ImageFont.truetype(F + "NotoSansDisplay-Bold.ttf", 54)
    b = ImageFont.truetype(F + "NotoSansDisplay-Black.ttf", 44)
    text(d, (44, 446), "RESIDENT EVIL 1", t1, (242, 236, 224), stroke=7)
    text(d, (50, 590), "OG 3D  •  MODERN EDITION", t2, (230, 40, 34), stroke=5)

    # OPEN SOURCE badge, top-left.
    label = "OPEN SOURCE"
    bw = d.textlength(label, font=b) + 56
    d.rounded_rectangle((36, 34, 36 + bw, 34 + 76), radius=14, fill=(200, 16, 16), outline=(255, 255, 255), width=4)
    text(d, (64, 44), label, b, (255, 255, 255), stroke=0)
    small = ImageFont.truetype(F + "NotoSansDisplay-Bold.ttf", 30)
    text(d, (44, 122), "PC decomp · real-time 3D rooms", small, (240, 240, 240), stroke=4)

    out = Y / "thumbnail.jpg"
    canvas.save(out, quality=92, optimize=True, progressive=True)
    print(out, out.stat().st_size, "bytes")


if __name__ == "__main__":
    main()
