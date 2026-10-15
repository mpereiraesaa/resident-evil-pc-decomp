#!/usr/bin/env python3
"""Play-test one Room3D room in the RE1_QA mode and pair the views.

Plans a walk over the room's walkable ground (qa_plan.py), then runs the game
twice with no enemies and the QA autopilot walking that plan - once with the
fixed cameras, once with the modern follow camera - and writes, per waypoint,
a sheet with the fixed camera's shot beside the modern camera's four views,
plus a report: waypoints reached or blocked in each run (the autopilot moves
through the game's own collision, so both runs must reach the same points),
and the plan's mesh findings.

    qa_playtest.py --stage 1 --room 06 --start 14600 5000 --out build/qa/room1060
"""
import argparse
import json
import re
import shutil
import sys
from pathlib import Path

from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_room3d_runtime  # noqa: E402
import qa_plan  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]


def windows_path(path):
    return "Z:" + str(Path(path).resolve()).replace("/", "\\")


def session(args, mesh, plan, out, modern):
    out = Path(out)
    if out.exists():
        shutil.rmtree(out)
    env = {"RE1_QA": "1", "RE1_QA_PLAN": windows_path(plan),
           "RE1_MODERN_CAMERA": "1" if modern else "0"}
    result = check_room3d_runtime.run(args.exe, args.assets, mesh, out, timeout=args.timeout,
                                      target_room=args.room, stage=args.stage,
                                      extra_mods=args.extra_mod, hold_until="[qa] done",
                                      extra_env=env)
    log = (out / "re1_debug.log").read_text(errors="replace") if (out / "re1_debug.log").exists() else ""
    events = {}
    for m in re.finditer(r"\[qa\] wp (\d+) (reached|blocked) at x=(-?\d+) z=(-?\d+)|"
                         r"\[qa\] wp (\d+) reached x=(-?\d+) z=(-?\d+)", log):
        if m.group(1):
            events[int(m.group(1))] = (m.group(2), int(m.group(3)), int(m.group(4)))
        else:
            events[int(m.group(5))] = ("reached", int(m.group(6)), int(m.group(7)))
    return {"done": "[qa] done" in log, "events": events, "passed": result.get("passed"),
            "dir": out}


def sheets(out, stage, room, count, fixed_dir, modern_dir, events):
    """Per waypoint: fixed shot, then the modern views; a contact sheet of
    all waypoints at thumbnail size too."""
    out.mkdir(parents=True, exist_ok=True)
    thumbs = []
    for w in range(count):
        name = f"qa-s{stage}-r{room:02X}-w{w:02d}"
        frames = [fixed_dir / f"{name}-vf.ppm"] + [modern_dir / f"{name}-v{v}.ppm" for v in range(4)]
        tiles = [Image.open(f).convert("RGB").resize((427, 240)) if f.exists()
                 else Image.new("RGB", (427, 240), (40, 0, 0)) for f in frames]
        sheet = Image.new("RGB", (427 * 5, 240))
        for i, t in enumerate(tiles):
            sheet.paste(t, (i * 427, 0))
        draw = ImageDraw.Draw(sheet)
        label = f"w{w:02d} " + " / ".join(
            f"{k}:{events[k].get(w, ('-',))[0]}" for k in ("fixed", "modern"))
        draw.text((4, 4), label, fill=(255, 255, 0))
        sheet.save(out / f"{name}.png")
        thumbs.append(sheet.resize((854, 96)))
    if thumbs:
        contact = Image.new("RGB", (854, 96 * len(thumbs)))
        for i, t in enumerate(thumbs):
            contact.paste(t, (0, i * 96))
        contact.save(out / "contact.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--stage", type=int, required=True)
    parser.add_argument("--room", type=lambda v: int(v, 16), required=True)
    parser.add_argument("--start", type=float, nargs=2, required=True, metavar=("X", "Z"))
    parser.add_argument("--spacing", type=float, default=2000.0)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--exe", type=Path, default=ROOT / "build/windows-cross/residentevil.exe")
    parser.add_argument("--assets", type=Path, default=ROOT.parents[1] / "assets"
                        if (ROOT.parents[1] / "assets").exists() else ROOT / "assets")
    parser.add_argument("--built", type=Path,
                        default=ROOT.parents[0] / "room3d-readings-final" / "built")
    parser.add_argument("--extra-mod", type=Path, action="append", default=[])
    parser.add_argument("--timeout", type=int, default=1500)
    parser.add_argument("--only", choices=["fixed", "modern"], help="run one mode")
    args = parser.parse_args()

    name = f"room{args.stage}{args.room:02x}0"
    mesh = args.built / name / f"{name}.obj"
    rdt = args.assets / "USA" / f"Stage{args.stage}" / f"ROOM{args.stage}{args.room:02X}0.RDT"
    args.out.mkdir(parents=True, exist_ok=True)
    plan_path = args.out / "plan.txt"
    order, findings, collision = qa_plan.plan(mesh, rdt, args.start, args.spacing)
    plan_path.write_text("\n".join([f"room {args.stage} {args.room:02X}"] +
                                   [f"wp {round(x)} {round(z)}" for x, z in order]) + "\n")
    qa_plan.draw_map(args.out / "map.png", mesh, collision, order, findings)

    runs = {}
    for mode in ("fixed", "modern"):
        if args.only and args.only != mode:
            continue
        runs[mode] = session(args, mesh, plan_path, args.out / f"run-{mode}", mode == "modern")
        print(f"{name} {mode}: done={runs[mode]['done']} "
              f"reached={sum(1 for e in runs[mode]['events'].values() if e[0] == 'reached')} "
              f"blocked={sum(1 for e in runs[mode]['events'].values() if e[0] == 'blocked')} "
              f"of {len(order)}", flush=True)
    events = {mode: runs[mode]["events"] if mode in runs else {} for mode in ("fixed", "modern")}
    sheets(args.out / "sheets", args.stage, args.room, len(order),
           args.out / "run-fixed", args.out / "run-modern", events)
    # Both runs walk the game's own collision: a waypoint reached in one and
    # blocked in the other means the runs diverged (worth a look).
    diverged = [w for w in range(len(order))
                if len({events[m].get(w, ("missing",))[0] for m in runs}) > 1]
    report = {"room": name, "waypoints": [[round(x), round(z)] for x, z in order],
              "findings": findings,
              "runs": {m: {"done": r["done"],
                           "events": {str(k): v for k, v in sorted(r["events"].items())}}
                       for m, r in runs.items()},
              "diverged": diverged}
    (args.out / "report.json").write_text(json.dumps(report, indent=1))
    print(f"{name}: findings {len(findings)}, diverged {diverged}")


if __name__ == "__main__":
    main()
