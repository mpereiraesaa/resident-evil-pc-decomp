"""room_sheets.py SESSION_DIR S RR OUTDIR : review sheets for one room, a row per stop (fixed view, then modern views 0-3),
four stops per sheet. Prints the sheet paths."""
import os, sys
from pathlib import Path
from PIL import Image, ImageDraw
session, stage, room, out = Path(sys.argv[1]), sys.argv[2], sys.argv[3].upper(), Path(sys.argv[4])
out.mkdir(parents=True, exist_ok=True)
stops = sorted({int(p.name.split("-w")[1][:2]) for p in session.glob(f"qa-s{stage}-r{room}-w*-v0.ppm")})
W, H = 341, 192
for k in range(0, len(stops), 4):
    sheet = Image.new("RGB", (W * 5, H * 4))
    d = ImageDraw.Draw(sheet)
    for row, w in enumerate(stops[k:k + 4]):
        for col, v in enumerate(("f", "0", "1", "2", "3")):
            f = session / f"qa-s{stage}-r{room}-w{w:02d}-v{v}.ppm"
            if f.exists():
                sheet.paste(Image.open(f).convert("RGB").resize((W, H)), (col * W, row * H))
        d.text((4, row * H + 2), f"w{w:02d}", fill=(255, 255, 0))
    path = out / f"r{room}-{k // 4:02d}.png"
    sheet.save(path)
    print(path)
