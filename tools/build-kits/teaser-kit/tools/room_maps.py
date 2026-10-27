#!/usr/bin/env python3
"""Waypoint maps for teaser rooms (CPU only): build/teaser/plans/roomXXXX.{png,txt}."""
import sys
from pathlib import Path
REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))
import qa_plan
out = REPO / "build/teaser/plans"
for name in sys.argv[1:]:
    st = name[4]; mesh = REPO / f"build/room3d-playtest/mods/Stage{st}/{name}.obj"
    rdt = REPO / f"assets/USA/Stage{st}/{name.upper()}.RDT"
    tri, _, _ = qa_plan.load_mesh(mesh)
    floor = tri[qa_plan.classify(tri)]
    start = floor[:, :, [0, 2]].reshape(-1, 2).min(axis=0)
    order, findings, collision, route = qa_plan.plan(mesh, rdt, start, 1500.0)
    qa_plan.draw_map(out / f"{name}.png", mesh, collision, order, findings, route=route)
    (out / f"{name}.txt").write_text("\n".join(f"{i} {int(x)} {int(z)}" for i, (x, z) in enumerate(order)) + "\n")
    print(name, len(order))
