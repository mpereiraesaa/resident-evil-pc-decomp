"""set_exemplar.py READING MATERIAL TEXTURE TILE [extra toml lines...] : replace a reading's
[[exemplar]] for MATERIAL (camera square or library texture) with a library texture covering
TILE room units. Its `like` aliases follow it."""
import sys
from pathlib import Path
path, material, texture, tile = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4])
extra = sys.argv[5:]
lines = Path(path).read_text().splitlines()
out, i, done = [], 0, False
while i < len(lines):
    line = lines[i]
    if line.startswith("[[exemplar]]") and i + 1 < len(lines) and lines[i + 1].split("#")[0].strip() == f'material = "{material}"':
        j = i + 1
        while j < len(lines) and not lines[j].startswith("[[") and not (lines[j].startswith("#") and j > i + 2):
            j += 1
        out += [f"[[exemplar]]            # generated 4K texture from the HD art (build/texgen/library/{texture}.png)",
                f'material = "{material}"', f'texture = "{texture}"', f"tile = {tile}", f"side = {tile // 2}"] + extra
        i, done = j, True
        continue
    out.append(line)
    i += 1
if not done:
    sys.exit(f"no exemplar for {material}")
Path(path).write_text("\n".join(out) + "\n")
print("set", material, "->", texture)
