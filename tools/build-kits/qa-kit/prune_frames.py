"""prune_frames.py [HOURS] [--dry] : delete the raw .ppm frames and session/mods copies of QA walks under
build/qa whose newest file is older than HOURS (default 3). Reports, sheets and logs stay."""
import sys, time, shutil
from pathlib import Path
QA = Path(__file__).resolve().parents[1] / "qa"
hours = float(next((a for a in sys.argv[1:] if not a.startswith("--")), 3))
dry = "--dry" in sys.argv
cutoff = time.time() - hours * 3600
freed = walks = 0
for walk in sorted(p for p in QA.iterdir() if (p / "session").is_dir()):
    newest = max((f.stat().st_mtime for f in walk.rglob("*") if f.is_file()), default=0)
    if newest >= cutoff:
        continue
    frames = list((walk / "session").glob("*.ppm"))
    size = sum(f.stat().st_size for f in frames)
    mods = walk / "session" / "mods"
    if not frames and not mods.exists():
        continue
    walks += 1
    freed += size
    if not dry:
        for f in frames:
            f.unlink()
        shutil.rmtree(mods, ignore_errors=True)
print(f"{'would free' if dry else 'freed'} {freed / 1e9:.1f} GB of frames in {walks} walks older than {hours:g} h")
