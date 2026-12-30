#!/usr/bin/env python3
"""Rebuild rooms from their readings: one command from TOML to the packed room.

    room.py build  ROOM1050 ...   build, bake and pack into build/rooms
    room.py verify ROOM1050 ...   build, then compare with the installed room
    room.py install ROOM1050 ...  copy built rooms into assets/room3d (game closed)

--previews also writes the camera pictures, compare.png and the edge scores.
--draft skips the lighting bake, for a quick look at geometry; it cannot be
installed. Without --keep, only what the installed library lacks is kept.
install deletes the room's build folder and keeps one backup per room, the
latest; with --keep it deletes neither.
"""
import argparse
import contextlib
import hashlib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
VENV = ROOT / "build/room3d-tools-venv/bin/python"
# The installed library was encoded with this one's Pillow (13.0.0); another
# version rounds some mip levels differently and every room would look changed.
PACK_PYTHON = ROOT / "build/skin-proto-venv/bin/python"
WORK = ROOT / "build/rooms"
INSTALLED = ROOT / "assets/room3d"
# Rooms as authored, before tools/room_space.py moved their walls apart.
ORIGINAL = ROOT / "assets/room3d-original"
USA = ROOT / "assets/USA"
SIDECARS = (".cameras", ".layout", ".lights", ".lighting.json")


def export(stem, previews, verbose):
    """Reading -> OBJ, materials and rig, under build/rooms/<room>/mods."""
    from room3d_projection import project_room
    from room3d_reading import build_reading, load_reading
    from room3d_readings_batch import ensure_evidence, install
    stage, name = int(stem[4]), stem.lower()
    work, rdt = WORK / name, USA / f"Stage{stem[4]}" / f"{stem}.RDT"
    times, log = {}, io.StringIO()
    shutil.rmtree(work, ignore_errors=True)
    with contextlib.redirect_stdout(sys.stdout if verbose else log):
        started = time.monotonic()
        evidence = ensure_evidence(USA, stem, WORK / "evidence")
        times["originals"] = time.monotonic() - started
        started = time.monotonic()
        mesh = build_reading(ROOT / "room3d/readings" / f"{stem}.toml", rdt, work / "built" / name,
                             evidence if previews else None, previews=previews, companions=False)
        times["build"] = time.monotonic() - started
        started = time.monotonic()
        project_room(mesh, rdt, evidence)
        times["paint"] = time.monotonic() - started
        install(mesh.parent, name, work / "mods", stage)
        join = load_reading(ROOT / "room3d/readings" / f"{stem}.toml").get("join")
        if join:
            add_joined(join, stem, work, rdt)
        for link in (work / "mods").glob(f"Stage{stage}/{name[:-1]}1.obj"):
            link.unlink()                              # Jill's name: the same mesh, linked on install
    return stem, times


def add_joined(join, stem, work, rdt):
    """Draws the room across the stair as well (room3d_join.py)."""
    from survey_room3d import survey
    from room3d_join import join_room
    from room3d_projection import project_room
    from room3d_reading import build_reading
    from room3d_readings_batch import ensure_evidence, install
    other, folder = join["reading"], work / "joined"
    other_rdt = USA / f"Stage{other[4]}" / f"{other}.RDT"
    mesh = build_reading(ROOT / "room3d/readings" / f"{other}.toml", other_rdt, folder / other.lower(), None,
                         previews=False, companions=False)
    project_room(mesh, other_rdt, ensure_evidence(USA, other, WORK / "evidence"))
    install(mesh.parent, other.lower(), folder / "mods", int(other[4]))
    join_room(work / "mods" / f"Stage{stem[4]}", stem.lower(), folder / "mods" / f"Stage{other[4]}", other.lower(),
              join["at"], len(survey(rdt)["cameras"]))
    shutil.rmtree(folder)


def pack(stem, draft, jobs):
    python = PACK_PYTHON if PACK_PYTHON.exists() else sys.executable
    command = [str(python), str(ROOT / "tools/room3d_pack.py"), "--root", str(WORK / stem.lower() / "mods"),
               "--installed-library", str(INSTALLED / "lib"), "--jobs", str(jobs)] + (["--no-bake"] if draft else [])
    started = time.monotonic()
    result = subprocess.run(command, capture_output=True, text=True)
    if result.returncode:
        raise SystemExit(f"{stem}: {result.stdout}{result.stderr}")
    return time.monotonic() - started


def clean(stem):
    """Keep what is installed or reviewed; drop the hand-over files."""
    work = WORK / stem.lower()
    for path in [*work.glob("mods/Stage*/*"), *work.glob("built/*/*")]:
        if path.suffix in (".obj", ".mtl", ".proj", ".r1p") or (
                path.suffix == ".png" and not path.name.startswith(("preview-", "compare"))):
            path.unlink()
    for texture in work.glob("mods/lib/*.dds"):        # the installed library has it: names are content hashes
        if (INSTALLED / "lib" / texture.name).exists():
            texture.unlink()


def built_files(stem):
    folder, name = WORK / stem.lower() / "mods" / f"Stage{stem[4]}", stem.lower()
    return folder, [name + suffix for suffix in (".r1m", *SIDECARS) if (folder / (name + suffix)).exists()]


def packed_content(path, *libraries):
    """A packed room with each texture's name replaced by its content's hash:
    the installed library holds a few images under two names."""
    def content(match):
        for library in libraries:
            if (texture := library / match[1].decode()).exists():
                return b"lib/" + hashlib.sha1(texture.read_bytes()).hexdigest()[:24].encode() + b".dds"
        return match[0]
    return re.sub(rb"lib/([0-9a-f]{24}\.dds)", content, path.read_bytes())


def same(built, installed):
    if not installed.exists():
        return False
    if built.read_bytes() == installed.read_bytes():
        return True
    library = INSTALLED / "lib"
    return built.suffix == ".r1m" and (packed_content(built, built.parents[1] / "lib", library) ==
                                       packed_content(installed, library))


def authored(name, stage):
    """The installed file a build is compared with: for a widened room, the mesh it was widened from."""
    kept = ORIGINAL / f"Stage{stage}" / name
    return kept if kept.exists() else INSTALLED / f"Stage{stage}" / name


def compare(stem):
    """Names of the built files that differ from the installed ones."""
    folder, names = built_files(stem)
    # .lighting.json records absolute source paths: a report, not game data.
    return [n for n in names if not n.endswith(".json") and not same(folder / n, authored(n, stem[4]))]


def drift(stem):
    """What changed in the packed mesh. The four bytes at 12 are the source
    OBJ's hash; the texture names sit beside it as text."""
    folder, names = built_files(stem)
    new, old = (folder / f"{stem.lower()}.r1m", authored(f"{stem.lower()}.r1m", stem[4]))
    if not old.exists():
        return "not installed yet"
    a, b = new.read_bytes(), old.read_bytes()
    textures = [set(re.findall(rb"lib/[0-9a-f]+", data)) for data in (a, b)]
    parts = (["geometry"] if a[12:16] != b[12:16] else []) + (
        [f"{len(textures[0] - textures[1])} new textures"] if textures[0] != textures[1] else [])
    return ", ".join(parts) or "lighting or materials"


def stair_navigation(stems):
    """The enemies' and player's routes over the stairs of these rooms, made for
    the meshes about to be installed: {installed path: text}. They are bound to
    the exact OBJ of both rooms of a pair, so both must be built with --keep."""
    from build_stair_navigation_mod import build, connected_rooms
    from export_stair_navigation import ROOMS
    walked = [stem.lower()[4:7] for stem in stems if stem.lower()[4:7] in ROOMS
              and (ROOT / "room3d/stairs" / f"{base_room(stem)}.stairs").exists()]
    if not walked:
        return {}
    with tempfile.TemporaryDirectory(prefix="stairs-", dir=WORK) as folder:
        meshes = Path(folder) / "meshes"
        for code in connected_rooms(USA, walked):
            source = WORK / f"room{code}0" / "mods" / f"Stage{code[0]}" / f"room{code}0.obj"
            if f"ROOM{code}0".upper() not in stems or not source.exists():
                raise SystemExit(f"The stairs join {', '.join(connected_rooms(USA, walked))}: build them all with --keep "
                                 "and install them together.")
            (meshes / f"Stage{code[0]}").mkdir(parents=True, exist_ok=True)
            for player in "01":
                os.link(source, meshes / f"Stage{code[0]}" / f"room{code}{player}.obj")
        output = Path(folder) / "navigation"
        build(USA, meshes, None, output, walked)
        return {path.relative_to(output): path.read_text() for path in output.glob("Stage*/*.stairs")}


def base_room(stem):
    """Stages 6 and 7 are the return visits of 1 and 2: same stairs."""
    return "room" + {"6": "1", "7": "2"}.get(stem[4], stem[4]) + stem.lower()[5:]


def install_room(stem):
    from install_mansion_lighting import game_processes
    from room3d_storage import atomic_copy2
    if game_processes(ROOT / "build/room3d-playtest"):
        raise SystemExit("The game is running: close it before installing.")
    folder, names = built_files(stem)
    target = INSTALLED / f"Stage{stem[4]}"
    if stem.lower() + ".r1m" not in names:
        raise SystemExit(f"{stem} has not been built.")
    if (WORK / stem.lower() / "draft").exists():
        raise SystemExit(f"{stem} is a draft without lighting: build it without --draft first.")
    changed = compare(stem)
    if not changed:
        return "already installed"
    backup = ROOT / "build/room-backups" / f"{stem.lower()}-{time.strftime('%Y%m%d-%H%M%S')}"
    backup.mkdir(parents=True)
    for texture in (WORK / stem.lower() / "mods/lib").glob("*.dds"):
        if not (INSTALLED / "lib" / texture.name).exists():
            atomic_copy2(texture, INSTALLED / "lib" / texture.name)
    # The final digit is the character: Jill's file is Chris's, linked.
    for name in names:
        other = name.replace(stem.lower(), stem.lower()[:-1] + "1", 1)
        for destination in (target / name, target / other) if stem.endswith("0") else (target / name,):
            destination = authored(destination.name, stem[4])
            if destination.exists():
                shutil.copy2(destination, backup / destination.name)
            atomic_copy2(folder / name, destination)
    if (ORIGINAL / f"Stage{stem[4]}" / f"{stem.lower()}.r1m").exists():      # move its walls apart again
        names = [stem.lower(), stem.lower()[:-1] + "1"] if stem.endswith("0") else [stem.lower()]
        for step in ("build", "install"):
            subprocess.run([sys.executable, str(ROOT / "tools/room_space.py"), step, *names], check=True)
    return f"installed; the previous files are in {backup.relative_to(ROOT)}"


def share_copies():
    """Chris's and Jill's rooms are mostly one file: keep it on the disk once."""
    from room3d_storage import compact_mods
    for root in (INSTALLED, ORIGINAL):
        if root.exists():
            compact_mods(root, apply=True)


def prune_library(installed=None, *others):
    """Delete library textures that no installed, authored or backed-up room names."""
    if installed is None:
        installed, others = INSTALLED, (ORIGINAL, ROOT / "build/room-backups")
    named = set()
    for root in (installed, *others):
        for path in root.rglob("*.r1m"):
            named.update(re.findall(rb"lib/([0-9a-f]{24}\.dds)", path.read_bytes()))
    unused = [path for path in (installed / "lib").glob("*.dds") if path.name.encode() not in named] if named else []
    for path in unused:
        path.unlink()
    return len(unused)


def tidy(stem, work=None, backups=None):
    """After an install: no build folder, and only the latest backup of the room."""
    work, backups = work or WORK, backups or ROOT / "build/room-backups"
    shutil.rmtree(work / stem.lower(), ignore_errors=True)
    dated = re.compile(re.escape(stem.lower()) + r"-\d{8}-\d{6}")
    for old in sorted(p for p in backups.glob("*") if p.is_dir() and dated.fullmatch(p.name))[:-1]:
        shutil.rmtree(old)


def main():
    if VENV.exists() and Path(sys.prefix).resolve() != VENV.parent.parent.resolve():
        os.execv(VENV, [str(VENV), __file__, *sys.argv[1:]])
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=("build", "verify", "install"))
    parser.add_argument("rooms", nargs="+", type=str.upper)
    parser.add_argument("--previews", action="store_true")
    parser.add_argument("--draft", action="store_true")
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--jobs", type=int, default=max(1, min(4, (os.cpu_count() or 2) // 4)),
                        help="rooms exported at once (about 1 GB of memory each)")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args()
    if args.command == "install":
        from room3d_storage import atomic_write_text
        navigation = stair_navigation(args.rooms)          # before anything is replaced: it can refuse
        for stem in args.rooms:
            print(f"{stem}: {install_room(stem)}")
        for path, text in navigation.items():
            atomic_write_text(INSTALLED / path, text)
        if navigation:
            print(f"stair routes: {len(navigation)} files")
        share_copies()
        if not args.keep:
            for stem in args.rooms:
                tidy(stem)
        prune_library()
        import check_assets
        import texture_library
        if converted := texture_library.tidy():
            print(f"{len(converted)} new pictures converted to the library's format")
        for problem in check_assets.problems():
            print(f"PROBLEM: {problem}")
        return 0
    if args.draft and args.command == "verify":
        parser.error("verify needs the lighting bake")
    different = 0
    with ProcessPoolExecutor(max_workers=min(args.jobs, len(args.rooms))) as pool:
        # A door may borrow the picture of a door in another room (art_from);
        # rooms given together are only independent when none of them does.
        for stem, times in pool.map(export, args.rooms, [args.previews] * len(args.rooms), [args.verbose] * len(args.rooms)):
            times["pack"] = pack(stem, args.draft, os.cpu_count() or 1)
            if args.draft:
                (WORK / stem.lower() / "draft").touch()
            if not args.keep:
                clean(stem)
            line = f"{stem}: {sum(times.values()):.1f} s (" + ", ".join(f"{k} {v:.1f}" for k, v in times.items()) + ")"
            if args.command == "verify":
                changed = compare(stem)
                if not changed and not args.keep:
                    shutil.rmtree(WORK / stem.lower())
                different += bool(changed)
                line += f" DIFFERS: {', '.join(changed)} ({drift(stem)})" if changed else " identical to the installed room"
            print(line, flush=True)
    return 1 if different else 0


if __name__ == "__main__":
    raise SystemExit(main())
