#!/usr/bin/env python3
"""Hard cuts in a take: frame-difference peaks on a small grey proxy (works on dark footage)."""
import subprocess, sys, numpy as np
for path in sys.argv[1:]:
    w, h, fps = 96, 54, 30
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", path, "-vf", f"fps={fps},scale={w}:{h},format=gray",
                          "-f", "rawvideo", "-"], capture_output=True).stdout
    f = np.frombuffer(raw, np.uint8).reshape(-1, h, w).astype(np.float32)
    f = f / (f.mean(axis=(1, 2), keepdims=True) + 4)          # normalise exposure
    d = np.abs(np.diff(f, axis=0)).mean(axis=(1, 2))
    med = np.median(d) + 1e-6
    cuts = [round((i + 1) / fps, 2) for i in range(len(d)) if d[i] > 6 * med and d[i] > 0.08
            and d[i] == d[max(0, i - 5):i + 6].max()]
    print(path.split("/")[-3], "dur %.1f" % (len(f) / fps), "cuts", cuts)
