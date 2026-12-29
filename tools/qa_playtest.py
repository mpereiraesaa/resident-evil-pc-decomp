#!/usr/bin/env python3
"""Play-test Room3D rooms in the RE1_QA mode and pair the fixed and modern views.

For each room, plans a walk over its walkable ground and audits the mesh
against the original collision (qa_plan.py); then runs ONE game session with
no enemies and no room events in which the QA autopilot (src/game/QaMode.cpp)
changes to each room and walks its plan twice - under the fixed cameras, then
under the modern follow camera - through the game's own movement and
collision. Writes, per room, a sheet per waypoint (the fixed camera's shot
beside the modern camera's behind/right/front/left views), the walk's map and
a report; and a summary over all rooms.

    qa_playtest.py --rooms 1:06 1:05 --out build/qa/session1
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
BUILD = ROOT.parent if ROOT.parent.name == "build" else ROOT / "build"
# Rebuilt rooms (qa-kit/rebuild_room.py) are shared by every checkout.
SHARED_BUILD = next((p for p in ROOT.parents if p.name == "build"), ROOT / "build")
REPO = BUILD.parent


def windows_path(path):
    return "Z:" + str(Path(path).resolve()).replace("/", "\\")


def parse_rooms(values):
    rooms = []
    for value in values:
        stage, room = value.split(":")
        rooms.append((int(stage), int(room, 16)))
    return rooms


def room_name(stage, room):
    return f"room{stage}{room:02x}0"


def walk_mesh(plan, character, mods):
    """The mesh the walk loads: the plan's (Chris's, variant 0) for Chris;
    for Jill her variant-1 file from `mods` when the room has one (the plan
    walks Chris's geometry, which the variants share; the game loads Jill's own
    file, with her doors and pickups)."""
    if character == "jill":
        variant = Path(mods) / f"Stage{plan['stage']}" / f"{plan['name'][:-1]}1.obj"
        if variant.exists():
            return variant
    return plan["mesh"]


def plan_rooms(rooms, built, assets, out, spacing, inspect=False, readings=None, inspect_only=False):
    plans = []
    for stage, room in rooms:
        name = room_name(stage, room)
        mesh = built / name / f"{name}.obj"
        rdt = assets / "USA" / f"Stage{stage}" / f"ROOM{stage}{room:02X}0.RDT"
        if not mesh.exists() or not rdt.exists():
            print(f"{name}: no mesh or RDT, skipped")
            continue
        room_out = out / name
        room_out.mkdir(parents=True, exist_ok=True)
        # The game starts each walk at the waypoint nearest the player, so the
        # tour may start anywhere.
        triangles, _, _ = qa_plan.load_mesh(mesh)
        floor = triangles[qa_plan.classify(triangles)]
        start = floor[:, :, [0, 2]].reshape(-1, 2).min(axis=0) if len(floor) else (0, 0)
        order, findings, collision, route = qa_plan.plan(mesh, rdt, start, spacing)
        qa_plan.draw_map(room_out / "map.png", mesh, collision, order, findings, route=route)
        looks, look_route, objects = [], [], []
        if inspect:
            reading = (readings or ROOT / "room3d/readings") / (name.upper()+".toml")
            looks, look_route, objects = qa_plan.inspection_plan(mesh, rdt, reading, order[-1] if order else start)
        if inspect_only:
            order, route, findings = [], [], []
        plans.append({"looks": looks, "look_route": look_route, "objects": objects, "stage": stage, "room": room, "name": name, "mesh": mesh,
                      "order": order, "route": route, "findings": findings, "out": room_out})
    return plans


def parse_log(log):
    """{(stage, room): {pass: {wp: (event, x, z)}}} and skipped rooms."""
    events = {}
    pattern = (r"\[qa\] room (\d+) ([0-9A-F]{2}) pass (\d) wp (\d+) (reached|blocked) "
               r"(?:at )?x=(-?\d+) z=(-?\d+)")
    for m in re.finditer(pattern, log):
        key = (int(m.group(1)), int(m.group(2), 16))
        events.setdefault(key, {}).setdefault(int(m.group(3)), {})[int(m.group(4))] = (
            m.group(5), int(m.group(6)), int(m.group(7)))
    skipped = re.findall(r"\[qa\] room (\d+) ([0-9A-F]{2}) (skipped: [a-z ]+|left unexpectedly)", log)
    return events, skipped


def frame_flags(plan, frames, void_limit=0.002):
    """Frames where more than `void_limit` of the pixels are the QA clear
    colour (magenta): nothing of the mesh covers them - a hole, or a camera
    outside the room."""
    import numpy as np
    flagged = []
    for path in sorted(frames.glob(f"qa-s{plan['stage']}-r{plan['room']:02X}-w*-v[0-3f].ppm")):
        pixels = np.asarray(Image.open(path).convert("RGB"))
        void = float(((pixels[..., 0] > 240) & (pixels[..., 1] < 16) & (pixels[..., 2] > 240)).mean())
        if void > void_limit:
            flagged.append({"frame": path.name, "void": round(void, 3)})
    return flagged


def room_sheets(plan, frames, events):
    out = plan["out"] / "sheets"
    out.mkdir(parents=True, exist_ok=True)
    thumbs = []
    for w in range(len(plan["order"])):
        name = f"qa-s{plan['stage']}-r{plan['room']:02X}-w{w:02d}"
        files = [frames / f"{name}-vf.ppm"] + [frames / f"{name}-v{v}.ppm" for v in range(4)]
        tiles = [Image.open(f).convert("RGB").resize((427, 240)) if f.exists()
                 else Image.new("RGB", (427, 240), (40, 0, 0)) for f in files]
        sheet = Image.new("RGB", (427 * 5, 240))
        for i, tile in enumerate(tiles):
            sheet.paste(tile, (i * 427, 0))
        label = f"{plan['name']} w{w:02d} fixed:{events.get(0, {}).get(w, ('-',))[0]} " \
                f"modern:{events.get(1, {}).get(w, ('-',))[0]}"
        ImageDraw.Draw(sheet).text((4, 4), label, fill=(255, 255, 0))
        sheet.save(out / f"{name}.png")
        thumbs.append(sheet.resize((1070, 120)))
    if thumbs:
        contact = Image.new("RGB", (1070, 120 * len(thumbs)))
        for i, thumb in enumerate(thumbs):
            contact.paste(thumb, (0, i * 120))
        contact.save(plan["out"] / "contact.png")


def inspect_sheets(plan, session, log):
    """Inspection evidence is independent of walk reports. Preserve native
    frame dimensions and use at most two views in each review sheet.
    PNGs survive raw-frame cleanup and can be re-analysed without the game.
    """
    out = plan["out"] / "inspect"
    frames, sheets = out / "frames", out / "sheets"
    frames.mkdir(parents=True, exist_ok=True)
    sheets.mkdir(parents=True, exist_ok=True)
    prefix = f"qa-s{plan['stage']}-r{plan['room']:02X}-l"
    for path in sorted(session.glob(prefix + "*-v*.ppm")):
        with Image.open(path) as frame:
            frame.convert("RGB").save(frames / (path.stem + ".png"))
        shutil.move(str(path), frames / path.name)
    pattern = rf"\[qa\] room {plan['stage']} {plan['room']:02X} pass 2 look (\d+) (reached|blocked) (?:at )?x=(-?\d+) z=(-?\d+)"
    events = {int(m[0]): [m[1], int(m[2]), int(m[3])] for m in re.findall(pattern, log)}
    missing, rendered = [], []
    for index, look in enumerate(plan.get("looks", [])):
        name = f"{prefix}{index:02d}"
        photo = frames / (name + "-v0.png")
        source = frames / (name + "-vs0.png")
        if not photo.exists():
            missing.append(index)
            continue
        with Image.open(photo) as image:
            images = [image.convert("RGB")]
        if source.exists():
            with Image.open(source) as image:
                images.append(image.convert("RGB"))
        width, height = images[0].size
        sheet = Image.new("RGB", (width*len(images), height+24), (20, 20, 24))
        for col, image in enumerate(images):
            sheet.paste(image, (col*width, 24))
        ImageDraw.Draw(sheet).text((4, 5), f"l{index:02d} {look['object']} {look['view']} {events.get(index, ['missing'])[0]}", fill="white")
        sheet.save(sheets / (name + ".png"))
        rendered.append(index)
    camera_pattern = rf"\[qa\] room {plan['stage']} {plan['room']:02X} look (\d+) eye=([-0-9.,]+) target=([-0-9.,]+)"
    cameras = {int(index): {"eye": [float(v) for v in eye.split(',')],
                           "target": [float(v) for v in target.split(',')]}
               for index, eye, target in re.findall(camera_pattern, log)}
    report = {"room": plan["name"], "looks": plan.get("looks", []), "cameras": cameras,
              "objects": plan.get("objects", []), "events": events,
              "rendered": rendered, "missing": missing}
    (out / "report.json").write_text(json.dumps(report, indent=1))
    links = "\n".join(f'<li><a href="sheets/{prefix}{i:02d}.png">{i}: {plan["looks"][i]["object"]}</a></li>' for i in rendered)
    (out / "index.html").write_text('<!doctype html><meta charset="utf-8"><title>Inspection</title><ul>'+links+'</ul>')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--rooms", nargs="+", required=True, help="stage:room, e.g. 1:06")
    parser.add_argument("--character", choices=("chris", "jill"), default="chris",
                        help="who walks: Jill loads each room's variant-1 mesh (roomSRR1) from --mods when it has one")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--spacing", type=float, default=2000.0)
    parser.add_argument("--exe", type=Path, default=ROOT / "build/windows-cross/residentevil.exe")
    parser.add_argument("--assets", type=Path, default=REPO / "assets")
    parser.add_argument("--built", type=Path, default=SHARED_BUILD / "qa-all" / "built")
    parser.add_argument("--mods", type=Path, default=SHARED_BUILD / "qa-all" / "mods",
                        help="installed meshes for every room")
    parser.add_argument("--extra-mod", type=Path, action="append", default=[],
                        help="further mod roots, e.g. an HD background pack")
    parser.add_argument("--prefix", type=int,
                        help="run in Wine prefix build/qa/wineprefix-N (copied from ~/.wine once), "
                             "so several sessions can run side by side (the game is single-instance "
                             "per prefix)")
    parser.add_argument("--source", action="store_true",
                        help="also save each stop's behind view as the source view (view s0)")
    parser.add_argument("--materials", action="store_true",
                        help="source views coloured by material (red: index %% 32 as (i * 8 + 4) / 255, green: index // 32) "
                             "instead of by what paints each face")
    parser.add_argument("--inspect", action="store_true", help="also inspect every reading object after walking")
    parser.add_argument("--inspect-only", action="store_true", help="inspect objects without the two walk passes")
    parser.add_argument("--readings", type=Path, default=ROOT / "room3d/readings")
    parser.add_argument("--analyze-only", action="store_true",
                        help="rebuild sheets and reports from an existing session")
    args = parser.parse_args()

    args.out.mkdir(parents=True, exist_ok=True)
    plans = plan_rooms(parse_rooms(args.rooms), args.built, args.assets, args.out, args.spacing,
                       args.inspect or args.inspect_only, args.readings, args.inspect_only)
    if not plans:
        return
    plan_path = args.out / "plan.txt"
    lines = []
    for plan in plans:
        lines.append(f"room {plan['stage']} {plan['room']:02X}")
        lines += qa_plan.plan_lines(plan["route"])
        lines += qa_plan.look_lines(plan["looks"], plan["look_route"])
    plan_path.write_text("\n".join(lines) + "\n")

    session = args.out / "session"
    first = plans[0]
    # Both passes: about 8 s per stop under the fixed cameras and 12 s with
    # the four modern views, plus walking and the room change.
    budget = 300 + sum(90 + len(p["order"]) * 25 + len(p["looks"]) * 12 for p in plans)
    extra_env = {"RE1_QA": "1", "RE1_QA_PLAN": windows_path(plan_path)}
    if args.source or args.materials:
        extra_env["RE1_QA_SOURCE"] = "2" if args.materials else "1"
    if args.prefix is not None:
        prefix = BUILD / "qa" / f"wineprefix-{args.prefix}"
        if not prefix.exists():
            shutil.copytree(Path.home() / ".wine", prefix, symlinks=True)
        extra_env["WINEPREFIX"] = str(prefix)
    if not args.analyze_only:
        if session.exists():
            shutil.rmtree(session)
        check_room3d_runtime.run(
            args.exe, args.assets, walk_mesh(first, args.character, args.mods), session, timeout=budget,
            target_room=first["room"], stage=first["stage"], character=args.character,
            extra_mods=[args.mods] + args.extra_mod, hold_until="[qa] done",
            extra_env=extra_env)
    log_path = session / "re1_debug.log"
    log = log_path.read_text(errors="replace") if log_path.exists() else ""
    events, skipped = parse_log(log)

    summary = []
    for plan in plans:
        room_events = events.get((plan["stage"], plan["room"]), {})
        room_sheets(plan, session, room_events)
        if args.inspect or args.inspect_only:
            inspection = inspect_sheets(plan, session, log)
            print(f"{plan['name']}: inspect {len(inspection['rendered'])}/{len(plan['looks'])} frames; missing {inspection['missing']}", flush=True)
        counts = {p: {k: sum(1 for e in room_events.get(p, {}).values() if e[0] == k)
                      for k in ("reached", "blocked")} for p in (0, 1)}
        diverged = [w for w in range(len(plan["order"]))
                    if room_events.get(0, {}).get(w, ("missing",))[0] !=
                    room_events.get(1, {}).get(w, ("missing",))[0]]
        flags = frame_flags(plan, session)
        # A stop the walk could not reach was photographed from where the
        # player was placed, possibly inside something solid: a void there
        # is not one a player can see.
        def reachable(flag):
            stop = int(re.search(r"-w(\d+)-v", flag["frame"]).group(1))
            pass_ = 0 if flag["frame"].endswith("vf.ppm") else 1
            return room_events.get(pass_, {}).get(stop, ("reached",))[0] == "reached"
        unreachable_voids = [f for f in flags if not reachable(f)]
        flags = [f for f in flags if reachable(f)]
        # Stops where the modern pass found no follow camera (the room's mesh
        # did not load, or the camera refused the room): nothing was checked.
        unchecked = sorted(int(m) for m in re.findall(
            rf"qa-s{plan['stage']}-r{plan['room']:02X}-w(\d+)-vx\.ppm",
            " ".join(p.name for p in session.glob("*.ppm"))))
        mesh_lines = set(re.findall(rf"\[room3d\] ([^\n]*{plan['name']}[^\n]*)", log))
        mesh_errors = sorted(line for line in mesh_lines if not line.startswith("loaded"))
        report = {"room": plan["name"], "void_frames": flags, "void_unreachable": unreachable_voids,
                  "no_modern_camera": unchecked,
                  "mesh_errors": mesh_errors,
                  "waypoints": [[round(x), round(z)] for x, z in plan["order"]],
                  "findings": plan["findings"],
                  "fixed": {str(k): v for k, v in sorted(room_events.get(0, {}).items())},
                  "modern": {str(k): v for k, v in sorted(room_events.get(1, {}).items())},
                  "diverged": diverged}
        (plan["out"] / "report.json").write_text(json.dumps(report, indent=1))
        summary.append({"room": plan["name"], "waypoints": len(plan["order"]),
                        "fixed": counts[0], "modern": counts[1], "diverged": len(diverged),
                        "findings": len(plan["findings"]), "void_frames": len(flags),
                        "no_modern_camera": len(unchecked), "mesh_errors": mesh_errors})
        print(f"{plan['name']}: {len(plan['order'])} wps; fixed {counts[0]}; modern {counts[1]}; "
              f"diverged {len(diverged)}; findings {len(plan['findings'])}; "
              f"void frames {len(flags)}" +
              (f"; NO MODERN CAMERA at {len(unchecked)} stops" if unchecked else "") +
              (f"; MESH ERRORS {mesh_errors}" if mesh_errors else ""), flush=True)
    (args.out / "summary.json").write_text(json.dumps({"rooms": summary, "skipped": skipped,
                                                       "done": "[qa] done" in log}, indent=1))
    print(f"session done={'[qa] done' in log} skipped={skipped}")
    if "[qa] done" not in log:
        # Where the session stopped, and any crash after the opening (the
        # FAudio fault at start-up is harmless and always there).
        rooms = re.findall(r"\[room3d-test\] stage=(\d+) room=([0-9A-F]+)", log)
        crash = session / "crash.log"
        faults = re.findall(r"UNHANDLED EXCEPTION[^\n]*\n[^\n]*\n(FAULTING FUNCTION: [^\n]*)",
                            crash.read_text(errors="replace")) if crash.exists() else []
        faults = [f for f in faults if "FAudio" not in f]
        print(f"SESSION STOPPED in stage {rooms[-1][0]} room {rooms[-1][1]}" if rooms else
              "SESSION STOPPED before any room", f"crash: {faults[-1]}" if faults else "")


if __name__ == "__main__":
    main()
