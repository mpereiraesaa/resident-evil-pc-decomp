#!/usr/bin/env python3
"""The room gate and its defect ledger (docs/ROOM3D_QUALITY_PLAN.md 3.6, 3.7).

    room3d_gate.py ROOMxxxx --qa-build build/qa-all [--out DIR] [--inspect DIR]

Runs, on the room's current build in QA_BUILD/built/roomxxxx:
  * the geometry audit (room3d_audit),
  * the paint audit (room3d_paint_audit),
  * the orbit renders (room3d_orbit), the evidence an agent reviews,
  * the complaint fixtures of the room (room3d_complaints),
then updates the ledger room3d/qa/ROOMxxxx.md and exits non-zero unless:

  1. no object fails a hard check (open-edges, floating, intrusion,
     primitive, stair, door, cameras, seam);
  2. an object failing a soft check (stretched, fallback, repeat) has the
     status `accepted: <reason>` in the ledger;
  3. every ledger row has the status `fixed` or `accepted: <reason>` and
     its `orbit viewed` count is complete (n/n), as is `in-game viewed`
     when an inspect run is given;
  4. every complaint fixture of the room is `closed` in poses.toml.

Ledger rows are created by the tools; the agent writes `orbit viewed`,
`in-game viewed`, `status` and `evidence`. A row whose object fails a check
again is reopened (`open: <check>: <detail>`), whatever it said before.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import tomllib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import room3d_audit  # noqa: E402
import room3d_complaints  # noqa: E402
import room3d_orbit  # noqa: E402
import room3d_paint_audit  # noqa: E402
from room3d_render import Renderer  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
HARD = ("open-edges", "floating", "intrusion", "primitive", "stair", "door", "cameras", "seam")
SOFT = ("stretched", "fallback", "repeat")
COLUMNS = ("object", "kind", "audit", "paint", "orbit viewed", "in-game viewed", "status", "evidence")
FIXTURES = ROOT / "tests" / "fixtures" / "room3d-complaints"


# ------------------------------------------------------------------ ledger --
def read_ledger(path):
    rows = {}
    if not Path(path).exists():
        return rows
    for line in Path(path).read_text().splitlines():
        if not line.startswith("| ") or line.startswith("| object ") or line.startswith("|---"):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= len(COLUMNS):
            rows[cells[0]] = dict(zip(COLUMNS, cells))
    return rows


def status_ok(status):
    return status == "fixed" or status.startswith("accepted:")


def count_complete(cell):
    m = re.fullmatch(r"(\d+)/(\d+)", cell or "")
    return bool(m) and int(m.group(1)) >= int(m.group(2)) > 0


def unposed_but_shown(row):
    """An object no orbit pose reaches (a ceiling beam above every legal
    eye) has 0/0 views: it passes when the agent accepted it with its own
    view of it as evidence."""
    return (row.get("orbit viewed") == "0/0" and row.get("status", "").startswith("accepted:")
            and bool(row.get("evidence", "").strip()))


def update_ledger(path, room, audit, paint, views, ingame_views=None):
    """Rewrite the ledger, keeping the agent's columns; returns the rows."""
    old = read_ledger(path)
    rows = {}
    for label in sorted(set(audit) | set(paint), key=natural):
        a = audit.get(label, {}).get("failures", {})
        p = paint.get(label, {}).get("failures", {})
        kind = audit.get(label, paint.get(label, {})).get("kind", "")
        prev = old.get(label, {})
        n_views = views.get(label, 0)
        viewed = prev.get("orbit viewed", f"0/{n_views}")
        m = re.fullmatch(r"(\d+)/(\d+)", viewed)
        if not m or int(m.group(2)) != n_views:
            viewed = f"0/{n_views}"           # the views changed: look again
        n_in = (ingame_views or {}).get(label)
        in_game = prev.get("in-game viewed", "-")
        if n_in is not None:
            m = re.fullmatch(r"(\d+)/(\d+)", in_game)
            if not m or int(m.group(2)) != n_in:
                in_game = f"0/{n_in}"
        hard = {k: v for k, v in {**a, **p}.items() if k in HARD}
        soft = {k: v for k, v in {**a, **p}.items() if k in SOFT}
        status = prev.get("status", "open: not reviewed")
        if hard:
            check, detail = next(iter(hard.items()))
            status = f"open: {check}: {detail}"
        elif soft and not status.startswith("accepted:"):
            check, detail = next(iter(soft.items()))
            status = f"open: {check}: {detail}"
        elif status.startswith("open: ") and any(status.startswith(f"open: {c}:") for c in HARD + SOFT):
            status = "open: tools pass; review the views"
        rows[label] = {
            "object": label, "kind": kind,
            "audit": "FAIL " + ",".join(a) if a else "pass",
            "paint": "FAIL " + ",".join(p) if p else "pass",
            "orbit viewed": viewed, "in-game viewed": in_game,
            "status": status, "evidence": prev.get("evidence", "") or "",
        }
    lines = [f"# {room} defect ledger",
             "",
             "Generated by tools/room3d_gate.py; the agent fills `orbit viewed`, `in-game viewed`,",
             "`status` (fixed | accepted: <reason>) and `evidence` (a full-size view that proves it).",
             "See docs/ROOM3D_QUALITY_PLAN.md 3.6.",
             "",
             "| " + " | ".join(COLUMNS) + " |",
             "|" + "---|" * len(COLUMNS)]
    for row in rows.values():
        lines.append("| " + " | ".join(row[c].replace("|", "/") for c in COLUMNS) + " |")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text("\n".join(lines) + "\n")
    return rows


def natural(label):
    return [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", label)]


# ---------------------------------------------------------------- fixtures --
def loader_problems(obj_path):
    """What would make the runtime refuse the mesh (Room3D.cpp LoadRoomMesh):
    a vertex colour outside 0..1, or more than 200000 triangles, 400000
    vertices or 64 MiB. A refused mesh means no 3D room and no modern camera."""
    problems, vertices, triangles = [], 0, 0
    path = Path(obj_path)
    if path.stat().st_size > 64 * 1024 * 1024:
        problems.append("OBJ larger than 64 MiB")
    for number, line in enumerate(path.read_text().splitlines(), 1):
        if line.startswith("v "):
            vertices += 1
            words = line.split()
            if len(words) >= 7 and any(not 0.0 <= float(c) <= 1.0 for c in words[4:7]):
                if len(problems) < 3:
                    problems.append(f"vertex colour outside 0..1 at line {number}")
        elif line.startswith("f "):
            triangles += len(line.split()) - 3
    if vertices > 400000:
        problems.append(f"{vertices} vertices (limit 400000)")
    if triangles > 200000:
        problems.append(f"{triangles} triangles (limit 200000)")
    return problems


def room_fixtures(room):
    out = []
    if not FIXTURES.exists():
        return out
    for poses in sorted(FIXTURES.glob("*/poses.toml")):
        for fx in tomllib.loads(poses.read_text()).get("fixture", []):
            fx_room = (fx.get("pose") or {}).get("room") or fx.get("room", "")
            if fx_room == room:
                out.append((poses.parent, fx))
    return out


# -------------------------------------------------------------------- gate --
def gate(room, qa_build, out, inspect=None, renders=True):
    room = room.upper()
    built = Path(qa_build) / "built" / room.lower()
    rdt = room3d_complaints.rdt_of(room)
    reading = ROOT / "room3d" / "readings" / f"{room}.toml"
    out = Path(out)
    out.mkdir(parents=True, exist_ok=True)
    audit = room3d_audit.audit(room3d_audit.mesh_path(built))
    room3d_audit.write_report(audit, out, room)
    scene = room3d_orbit.scene_for(built, rdt)
    renderer = Renderer(scene)
    paint = room3d_paint_audit.paint_audit(scene, room3d_paint_audit.split_ok(reading), renderer,
                                           views_out=out / "seams" if renders else None)
    room3d_paint_audit.write_report(paint, out, room)
    if renders:
        record = room3d_orbit.orbit(scene, out / "orbit", renderer=renderer)
        views = {label: len(r["views"]) for label, r in record.items()}
    else:
        room_obj = room3d_orbit.Room(scene)
        views = {label: len(room3d_orbit.object_poses(room_obj, mask, room3d_orbit.own_index(scene, mask)))
                 for label, (_, mask) in room3d_orbit.objects(scene).items()}
    ingame = None
    if inspect and (Path(inspect) / "objects.json").exists():
        ingame = json.loads((Path(inspect) / "objects.json").read_text())
    ledger_path = ROOT / "room3d" / "qa" / f"{room}.md"
    rows = update_ledger(ledger_path, room, audit, paint, views, ingame)
    fixtures = room_fixtures(room)
    for folder in sorted({f for f, _ in fixtures}):
        room3d_complaints.render_fixtures(folder, Path(qa_build) / "built", out / "complaints", room)

    blockers = [f"loader: {p}" for p in loader_problems(built / f"{room.lower()}.obj")]
    for label, row in rows.items():
        failures = {**audit.get(label, {}).get("failures", {}), **paint.get(label, {}).get("failures", {})}
        for check in failures:
            if check in HARD:
                blockers.append(f"{label}: {check}: {failures[check]}")
            elif check in SOFT and not row["status"].startswith("accepted:"):
                blockers.append(f"{label}: {check} (soft): {failures[check]}")
        if not status_ok(row["status"]):
            blockers.append(f"{label}: status '{row['status']}'")
        if not count_complete(row["orbit viewed"]) and not unposed_but_shown(row):
            blockers.append(f"{label}: orbit views not all reviewed ({row['orbit viewed']})")
        if ingame is not None and label in ingame and not count_complete(row["in-game viewed"]):
            blockers.append(f"{label}: in-game views not all reviewed ({row['in-game viewed']})")
    for folder, fx in fixtures:
        if fx.get("status", "open") not in ("closed", "reference"):
            blockers.append(f"fixture {folder.name}/{fx['image']}: {fx.get('status', 'open')}")
    summary = dict(room=room, objects=len(rows), blockers=blockers, passed=not blockers,
                   ledger=str(ledger_path), out=str(out))
    (out / "gate.json").write_text(json.dumps(summary, indent=1))
    return summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("room")
    parser.add_argument("--qa-build", type=Path, required=True)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--inspect", type=Path, help="Codex's inspect run for the room (in-game views)")
    parser.add_argument("--no-renders", action="store_true", help="skip writing orbit images (faster)")
    args = parser.parse_args()
    out = args.out or Path(args.qa_build) / "gate" / args.room.lower()
    summary = gate(args.room, args.qa_build, out, args.inspect, not args.no_renders)
    print(f"{summary['room']}: {summary['objects']} objects, {len(summary['blockers'])} blockers; "
          f"{'GATE PASSED' if summary['passed'] else 'GATE FAILED'}")
    for b in summary["blockers"][:40]:
        print("  " + b)
    if len(summary["blockers"]) > 40:
        print(f"  ... {len(summary['blockers']) - 40} more in {out / 'gate.json'}")
    sys.exit(0 if summary["passed"] else 1)


if __name__ == "__main__":
    main()
