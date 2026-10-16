#!/usr/bin/env python3
"""The user's screenshots as regression fixtures, offline side
(docs/ROOM3D_QUALITY_PLAN.md 3.5).

Each fixture directory tests/fixtures/room3d-complaints/<date>-<room>/ holds
the screenshots and a poses.toml with one [[fixture]] per image:

    image = "07-hall-double-door-mispainted.jpg"
    room = "ROOM1060"
    defect = "hall double door mispainted"
    status = "open"                     # open | closed | reference (the lead writes it)
    pose = { room = "ROOM1060", player = [X, Z], target = [TX, TY, TZ],
             distance = D, pitch = P, eye = [X, Y, Z] }   # Codex writes it

This tool renders every fixture with a pose through room3d_render (eye and
target; without `eye`, the eye is derived from the boom: behind the head at
1650 above the floor along the player-to-target bearing) and writes, per
fixture, a before/after sheet at 1:1: the user's screenshot, scaled to 854
wide, beside the current offline render. In-game frames (Codex's
`room3d_complaints.py --ingame`) are added as a third column when present at
<out>/<stem>-ingame.png.

    room3d_complaints.py FIXTURE_DIR --built-root QA_BUILD/built --out DIR [--room ROOM1060]
"""

from __future__ import annotations

import argparse
import json
import math
import sys
import tomllib
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
from room3d_render import HEIGHT, WIDTH, Renderer, default_hd_root, evidence_dir, load_scene  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HEAD = 1650.0


def load_fixtures(fixture_dir):
    return tomllib.loads((Path(fixture_dir) / "poses.toml").read_text()).get("fixture", [])


def eye_of(pose, floor=0.0):
    """The camera position of a pose: its recorded `eye`, else the fixed
    boom behind the player's head."""
    if pose.get("eye"):
        return np.array(pose["eye"], float)
    px, pz = pose["player"]
    target = np.array(pose["target"], float)
    bearing = np.array([target[0] - px, target[2] - pz])
    length = np.linalg.norm(bearing)
    bearing = bearing / length if length > 1e-6 else np.array([0.0, 1.0])
    distance, pitch = float(pose.get("distance", 2000)), float(pose.get("pitch", 0.2))
    head = np.array([px, floor - HEAD, pz])
    back = distance * math.cos(pitch)
    return head + np.array([-bearing[0] * back, -distance * math.sin(pitch), -bearing[1] * back])


def rdt_of(room):
    stage = int(room[4])
    return ROOT.parents[2] / "assets" / "USA" / f"Stage{stage}" / f"{room}.RDT"


def label(image, text):
    draw = ImageDraw.Draw(image)
    draw.rectangle([0, 0, len(text) * 7 + 8, 16], fill=(0, 0, 0))
    draw.text((4, 2), text, fill=(255, 255, 0))
    return image


def sheet(columns, out):
    width = sum(c.width for c in columns)
    canvas = Image.new("RGB", (width, max(c.height for c in columns)), (30, 30, 30))
    x = 0
    for c in columns:
        canvas.paste(c, (x, 0))
        x += c.width
    canvas.save(out)


def render_fixtures(fixture_dir, built_root, out, only_room=None):
    fixture_dir, out = Path(fixture_dir), Path(out)
    out.mkdir(parents=True, exist_ok=True)
    renderers, report = {}, []
    for fx in load_fixtures(fixture_dir):
        pose = fx.get("pose") or {}
        room = pose.get("room") or fx.get("room", "")
        stem = Path(fx["image"]).stem
        entry = dict(image=fx["image"], room=room, status=fx.get("status", "open"), sheet=None)
        if only_room and room != only_room:
            continue
        if not pose or not room.startswith("ROOM"):
            entry["note"] = "no pose yet"
            report.append(entry)
            continue
        if room not in renderers:
            built = Path(built_root) / room.lower()
            scene = load_scene(built / f"{room.lower()}.obj", rdt_of(room), default_hd_root(),
                               evidence_dir(room.lower()))
            renderers[room] = Renderer(scene)
        eye = eye_of(pose)
        render = Image.fromarray(renderers[room].render(eye, pose["target"]))
        shot = Image.open(fixture_dir / fx["image"]).convert("RGB")
        shot = shot.resize((WIDTH, round(shot.height * WIDTH / shot.width)))
        columns = [label(shot, "user screenshot " + stem), label(render, "offline render now")]
        ingame = out / f"{stem}-ingame.png"
        if ingame.exists():
            columns.append(label(Image.open(ingame).convert("RGB"), "in-game now"))
        path = out / f"{stem}-before-after.png"
        sheet(columns, path)
        render.save(out / f"{stem}-offline.png")
        entry.update(sheet=str(path), eye=[round(float(v)) for v in eye])
        report.append(entry)
    (out / "complaints.json").write_text(json.dumps(report, indent=1))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--built-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--room")
    args = parser.parse_args()
    report = render_fixtures(args.fixtures, args.built_root, args.out, args.room)
    done = sum(1 for r in report if r["sheet"])
    print(f"{len(report)} fixtures, {done} rendered, {sum(1 for r in report if r['status'] == 'open')} open")


if __name__ == "__main__":
    main()
