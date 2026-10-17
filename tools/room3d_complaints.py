#!/usr/bin/env python3
"""Render complaint poses offline or with the game, retaining native pixels.

Offline: room3d_complaints.py FIXTURE_DIR --built-root BUILT --out OUT
In game: room3d_complaints.py ALL --ingame --prefix 2 --out OUT

room3d_complaints.py ROOM1060 --ingame --fixtures DIR --out build/qa/i-complaints
The lead's offline renders can be supplied with --offline DIR (IMAGE_STEM.png).
Missing poses or captures are failures, never silently accepted fixtures.
"""
import argparse
import json
import math
import shutil
from pathlib import Path
import re
import sys
import tomllib

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parent))
import check_room3d_runtime
import qa_plan
import qa_playtest

ROOT = qa_playtest.ROOT
BUILD = qa_playtest.BUILD


def fixture_pose(fixture):
    """Validate the shared explicit pose, before creating a game session."""
    pose = fixture.get('pose')
    if not isinstance(pose, dict):
        raise ValueError(f"{fixture['image']}: pose has not been reconstructed")
    if not re.fullmatch(r'ROOM[1-7][0-9A-Fa-f]{2}0', pose.get('room', '')):
        raise ValueError(f"{fixture['image']}: pose needs an unambiguous ROOMxxxx")
    fields = [('player', 2), ('target', 3)] + ([('eye', 3)] if 'eye' in pose else [])
    for field, count in fields:
        value = pose.get(field)
        if not isinstance(value, list) or len(value) != count or not all(
                isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) for v in value):
            raise ValueError(f"{fixture['image']}: invalid {field}")
    if any(v != round(v) or not -32768 <= v <= 32767 for v in pose['player']):
        raise ValueError(f"{fixture['image']}: player needs 16-bit integer coordinates")
    for field in ('distance', 'pitch'):
        value = pose.get(field)
        if not isinstance(value, (int, float)) or isinstance(value, bool) or not math.isfinite(value):
            raise ValueError(f"{fixture['image']}: invalid {field}")
    if pose['distance'] <= 0 or abs(pose['pitch']) >= math.pi/2:
        raise ValueError(f"{fixture['image']}: invalid boom")
    return pose


def comparison_sheet(paths, labels, output):
    """No resize, crop, or thumbnail: screenshots and frames stay at 1:1."""
    images = []
    for path in paths:
        with Image.open(path) as image:
            images.append(image.convert('RGB'))
    height = max(image.height for image in images)
    sheet = Image.new('RGB', (sum(image.width for image in images), height+24), (24, 24, 24))
    draw = ImageDraw.Draw(sheet)
    x = 0
    for image, label in zip(images, labels):
        sheet.paste(image, (x, 24)); draw.text((x+4, 5), label, fill='white')
        x += image.width
    output.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output)


def fixture_grid(triangles, collision):
    return qa_plan.WalkGrid(triangles[qa_plan.classify(triangles)], collision,
                            grow=qa_plan.PATH_CLEARANCE)


def fixture_route(grid, looks):
    # Return through the first fixture's reached ground position. Independent
    # close-ups must not be joined across a stair or rear wall merely because
    # its footprint has floor underneath. The anchor is never photographed.
    positions = [p for q in looks for p in (q['player'], looks[0]['player'])]
    return [(x,z,k//2 if k >= 0 and k % 2 == 0 else -1)
            for x,z,k in grid.route(positions)]


def render_complaints(fixtures, fixture_dir, out, exe, assets, built, mods,
                      extra_mods, prefix, offline=None, analyze_only=False):
    grouped = {}
    for fixture in fixtures:
        pose = fixture_pose(fixture)
        if not (fixture_dir / fixture['image']).is_file():
            raise ValueError(f"missing reference: {fixture_dir / fixture['image']}")
        grouped.setdefault(pose['room'].upper(), []).append(fixture)
    results = []
    for room_name, room_fixtures in grouped.items():
        stage, room = int(room_name[4]), int(room_name[5:7], 16)
        mesh = built / room_name.lower() / (room_name.lower()+'.obj')
        rdt = assets / 'USA' / f'Stage{stage}' / (room_name+'.RDT')
        triangles, _, _ = qa_plan.load_mesh(mesh)
        grid = fixture_grid(triangles, qa_plan.boxes(rdt))
        looks = [{**fixture_pose(f), 'object': f['image'], 'view': 'fixture'} for f in room_fixtures]
        route = fixture_route(grid, looks)
        lines = [f'room {stage} {room:02X}', *qa_plan.look_lines(looks, route)]
        room_out = out / room_name.lower(); room_out.mkdir(parents=True, exist_ok=True)
        plan_path = room_out / 'plan.txt'
        plan_text = '\n'.join(lines)+'\n'
        if analyze_only and (not plan_path.exists() or plan_path.read_text() != plan_text):
            raise ValueError('pose plan differs from captured session; render again')
        plan_path.write_text(plan_text)
        session = room_out / 'session'
        if not analyze_only:
            if session.exists():
                raise ValueError(f'use a fresh output directory: {session}')
            check_room3d_runtime.run(exe, assets, mesh, session, target_room=room, stage=stage,
                timeout=300+len(looks)*30, extra_mods=[mods, *extra_mods], hold_until='[qa] done',
                extra_env={'RE1_QA': '1', 'RE1_QA_PLAN': qa_playtest.windows_path(plan_path),
                           'WINEPREFIX': str(BUILD/'qa'/f'wineprefix-{prefix}')})
        log_path = session/'re1_debug.log'
        log = log_path.read_text(errors='replace') if log_path.exists() else ''
        evidence = qa_playtest.inspect_sheets({'stage': stage, 'room': room, 'name': room_name.lower(),
            'out': room_out, 'looks': looks, 'objects': []}, session, log)
        for index, fixture in enumerate(room_fixtures):
            stem = Path(fixture['image']).stem
            frame = room_out/'inspect/frames'/f'qa-s{stage}-r{room:02X}-l{index:02d}-v0.png'
            result = {'image': fixture['image'], 'room': room_name, 'pose': fixture['pose'],
                      'frame': str(frame), 'event': evidence['events'].get(index),
                      'camera': evidence['cameras'].get(index),
                      'done': '[qa] done' in log and frame.exists() and
                              evidence['events'].get(index, ['missing'])[0] == 'reached'}
            if frame.exists():
                shutil.copyfile(frame, out/(stem+"-ingame.png"))
                paths, labels = [fixture_dir/fixture['image']], ['User screenshot']
                if offline is not None:
                    offline_frame = offline/(stem+'.png')
                    if not offline_frame.exists():
                        offline_frame = offline/(stem+'-offline.png')
                    paths.append(offline_frame); labels.append('Current offline')
                paths.append(frame); labels.append('Current in-game')
                sheet = out/'sheets'/(stem+'.png')
                comparison_sheet(paths, labels, sheet)
                result['sheet'] = str(sheet)
            results.append(result)
    (out/'report.json').write_text(json.dumps({'fixtures': results}, indent=1)+'\n')
    return results


def update_pose_fields(path, updates):
    """Replace only pose assignments; preserve status, room labels and comments."""
    text = Path(path).read_text()
    parts = re.split(r'(?m)(?=^\[\[fixture\]\])', text)
    for index, part in enumerate(parts):
        if not part.startswith('[[fixture]]'):
            continue
        fixture = tomllib.loads(part)['fixture'][0]
        pose = updates.get(fixture['image'])
        if pose is None:
            continue
        # JSON scalars/arrays are also valid inside this TOML inline table.
        value = '{ ' + ', '.join(key+' = '+json.dumps(value, allow_nan=False)
                                 for key, value in pose.items()) + ' }'
        parts[index], count = re.subn(r'(?m)^pose\s*=.*$', 'pose = '+value, part)
        if count != 1:
            raise ValueError(f"expected one pose field for {fixture['image']}")
    Path(path).write_text(''.join(parts))


def ingame_main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('room', nargs='?', default='ALL', help='ROOMxxxx or ALL')
    parser.add_argument('--ingame', action='store_true', required=True)
    parser.add_argument('--fixtures', type=Path, default=ROOT/'tests/fixtures/room3d-complaints/2026-10-17-hall')
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--exe', type=Path, default=ROOT/'build/windows-cross/residentevil.exe')
    parser.add_argument('--assets', type=Path, default=BUILD.parent/'assets')
    parser.add_argument('--built', type=Path, default=BUILD/'qa-all/built')
    parser.add_argument('--mods', type=Path, default=BUILD/'qa-all/mods')
    parser.add_argument('--extra-mod', type=Path, action='append', default=[])
    parser.add_argument('--prefix', type=int, choices=(2, 3), required=True)
    parser.add_argument('--offline', type=Path)
    parser.add_argument('--analyze-only', action='store_true')
    args = parser.parse_args()
    fixtures = tomllib.loads((args.fixtures/'poses.toml').read_text())['fixture']
    if args.room.upper() != 'ALL':
        fixtures = [f for f in fixtures if fixture_pose(f)['room'].upper() == args.room.upper()]
    if not fixtures:
        parser.error('no matching fixtures')
    args.out.mkdir(parents=True, exist_ok=True)
    try:
        results = render_complaints(fixtures, args.fixtures, args.out, args.exe, args.assets,
                                   args.built, args.mods, args.extra_mod, args.prefix,
                                   args.offline, args.analyze_only)
    except ValueError as error:
        parser.error(str(error))
    print(f"{sum(r['done'] for r in results)}/{len(results)} in-game fixture poses rendered")
    return 0 if all(r['done'] for r in results) else 1



# Offline entry points preserved for room3d_gate and existing callers.
from room3d_render import Renderer, default_hd_root, evidence_dir, load_scene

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
    """The room's RDT in the repository's assets/USA, found from whichever
    worktree this tool runs in (build/qa-playtest, build/room3d-publication/NN)."""
    stage = int(room[4])
    for base in (ROOT, *ROOT.parents):
        candidate = base / "assets" / "USA" / f"Stage{stage}" / f"{room}.RDT"
        if candidate.exists():
            return candidate
    return BUILD.parent / "assets" / "USA" / f"Stage{stage}" / f"{room}.RDT"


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
            # Worktrees can have different depths; shared QA assets live
            # below the repository build directory in every layout.
            hd = BUILD / "hd-backgrounds"
            evidence = BUILD / "room3d-readings-final" / "evidence" / room.lower()
            scene = load_scene(built / f"{room.lower()}.obj", rdt_of(room),
                               hd if hd.exists() else default_hd_root(),
                               evidence if evidence.exists() else evidence_dir(room.lower()))
            renderers[room] = Renderer(scene)
        eye = eye_of(pose)
        render = Image.fromarray(renderers[room].render(eye, pose["target"]))
        offline_path = out / f"{stem}-offline.png"
        render.save(offline_path)
        paths = [fixture_dir / fx["image"], offline_path]
        labels = ["User screenshot", "Current offline"]
        ingame = out / f"{stem}-ingame.png"
        if ingame.exists():
            paths.append(ingame); labels.append("Current in-game")
        path = out / f"{stem}-before-after.png"
        comparison_sheet(paths, labels, path)
        entry.update(sheet=str(path), eye=[round(float(v)) for v in eye])
        report.append(entry)
    (out / "complaints.json").write_text(json.dumps(report, indent=1))
    return report


def offline_main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("fixtures", type=Path)
    parser.add_argument("--built-root", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--room")
    args = parser.parse_args()
    report = render_fixtures(args.fixtures, args.built_root, args.out, args.room)
    done = sum(1 for r in report if r["sheet"])
    print(f"{len(report)} fixtures, {done} rendered, {sum(1 for r in report if r['status'] == 'open')} open")



def main():
    return ingame_main() if '--ingame' in sys.argv else offline_main()


if __name__ == '__main__':
    raise SystemExit(main())
