"""Run an isolated Wine room smoke test using the game's scripted-input hook.

No desktop focus or global key events are used. A live process alone is not a
pass: mesh load, camera transition and menu open/close must appear in its log.
The reference scenario is ROOM118, Chris, starting a new game on USA assets.
"""

import argparse
from contextlib import ExitStack
import fcntl
import functools
import tempfile
import hashlib
import json
import os
import re
import signal
import shutil
import subprocess
import time
from pathlib import Path
from room3d_storage import atomic_copy2

PATTERN = re.compile(
    r"\[room3d-test\] stage=(\d+) room=([0-9A-F]+) camera=(\d+) menu=(\d+) door=(\d+) standalone=(\d+)"
)


def complete_qa_ppm(path):
    """Check the writer's P6 header and full RGB payload without decoding it."""
    try:
        with path.open("rb") as stream:
            header = re.match(rb"P6\s+(\d+)\s+(\d+)\s+255\s", stream.read(256))
            if header is None:
                return False
            width, height = map(int, header.groups())
            return (0 < width <= 16384 and 0 < height <= 16384
                    and os.fstat(stream.fileno()).st_size == header.end() + width * height * 3)
    except OSError:
        return False


def pending_qa_captures(output, log, source_shots=False):
    """Derive expected frames from QaMode's photographed stops, including missing files.

    Reached/blocked walking stops are both photographed; blocked inspect looks
    are skipped. A no-modern-camera stop writes vx instead of the normal views.
    This list must match RequestShot/kShooting in src/game/QaMode.cpp.
    """
    stops = re.findall(
        r"\[qa\] room (\d+) ([0-9A-F]+) pass ([012]) (wp|look) (\d+) (reached|blocked)\b",
        log)
    expected = set()
    for stage, room, pass_id, kind, stop, outcome in stops:
        if pass_id == "2" and outcome == "blocked":
            continue
        prefix = f"qa-s{int(stage)}-r{int(room, 16):02X}-{'l' if kind == 'look' else 'w'}{int(stop):02d}-v"
        if pass_id == "0":
            views = ["f"]
        elif (output / (prefix + "x.ppm")).exists():
            views = ["x"]
        else:
            views = [str(i) for i in range(1 if pass_id == "2" else 4)]
            if source_shots:
                views += ["s" + v for v in views.copy()]
        expected.update(prefix + view + ".ppm" for view in views)
    if not expected:
        return ["<no photographed QA stops logged>"]
    return sorted(name for name in expected if not complete_qa_ppm(output / name))


def qa_room_pass_started(log, stage, room):
    # QaMode may perform DebugRoomChange_Request itself before this harness
    # reaches its picker. Its pass-start acknowledgment transfers input to
    # the autopilot; stale menu retries must not continue through the walk.
    return re.search(rf"\[qa\] room {stage} {room:02X} pass (?:fixed|modern|inspect) from x=-?\d+ z=-?\d+\b", log) is not None


def observations(log, room, stage=1, variant=0):
    events = [
        tuple(int(v, 16 if i == 1 else 10) for i, v in enumerate(m.groups()))
        for m in PATTERN.finditer(log)
    ]
    events = [e for e in events if e[0] == stage and e[1] == room]
    cameras = {e[2] for e in events if not any(e[3:])}
    menu_index = next((i for i, e in enumerate(events) if e[3]), None)
    closed = menu_index is not None and any(
        not any(e[3:]) for e in events[menu_index + 1 :]
    )
    return {
        "room_events": events,
        "camera_transition": len(cameras) >= 2,
        "menu_opened": menu_index is not None,
        "menu_closed": closed,
        "mesh_loaded": bool(
            re.search(rf"\[room3d\] loaded .*room{stage}{room:02x}{variant}\.(obj|r1m)", log, re.IGNORECASE)
        ),
        "cameras_seen": len(cameras),
    }


def placements(log):
    """Room changes done so far. A room nobody enters by a door (3:03) has no
    record to place the player at."""
    return (log.count("[debugmenu] room change: placed at")
            + log.count("[debugmenu] room change: no door record in loaded room"))


def character_selection_keys():
    """Select Jill after the picker fade, then resume the normal F1/C loop.

    CharacterSelection logs entry before loading assets and before state 1
    accepts LEFT/RIGHT. A 100 ms RIGHT pulse can expire during that fade.
    """
    return [(39, 3000, 500), (13, 5500, 300)] + [
        (key, 6500 + i * 1000 + offset, 150)
        for i in range(60)
        for key, offset in ((112, 0), (67, 500))
    ]


def observed_target_variant(log, stage, room):
    """Return the character suffix the game sought for this target room.

    A wrong character may report `no mesh at` because only the requested
    variant is staged; waiting for a `loaded` line would miss that failure.
    """
    matches = re.findall(
        rf"\[room3d\] (?:loaded|no mesh at) [^\n]*room{stage}{room:02x}([01])\.obj\b",
        log, re.IGNORECASE)
    return int(matches[-1]) if matches else None


def controlled_start_room(log):
    """The room where the gameplay test hook froze the opening event."""
    match = re.search(
        r"\[gameplay-test\] seq=0 op=control stage=(\d+) room=([0-9A-F]+)\b",
        log)
    return (int(match.group(1)), int(match.group(2), 16)) if match else None


def direct_start_ready(log, stage, room, variant):
    """A scenario can start directly in its target room without a menu move."""
    if controlled_start_room(log) != (stage, room):
        return False
    observed = observations(log, room, stage, variant)
    return (observed["mesh_loaded"] and bool(observed["room_events"])
            and not any(observed["room_events"][-1][3:]))


# Room counts of the debug menu's room-change tables per stage (DebugMenu.cpp
# s_dbgStageRooms) and the rooms DebugRoomSelectable refuses. Navigation must
# mirror the menu, not the RDT files on disk.
MENU_ROOM_COUNT = {1: 29, 2: 29, 3: 18, 4: 18, 5: 22, 6: 29, 7: 29}
MENU_UNSELECTABLE = {1: {0x10, 0x19}, 2: {0x00, *range(0x13, 0x1D)}}


def menu_rooms(stage):
    return [r for r in range(MENU_ROOM_COUNT[stage]) if r not in MENU_UNSELECTABLE.get(stage, set())]


def active_game_processes():
    found = []
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            argv = (proc / 'cmdline').read_bytes().split(b'\0')
            name = argv[0].decode(errors='replace').replace('\\', '/').rsplit('/', 1)[-1].lower()
            if name == 'residentevil.exe':
                found.append(int(proc.name))
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue
    return found


def bounded_game_sessions(function):
    @functools.wraps(function)
    def guarded(*args, **kwargs):
        owner = hashlib.sha256(str(Path(__file__).resolve().parent).encode()).hexdigest()[:12]
        with ExitStack() as locks:
            for slot in range(2):
                path = Path(tempfile.gettempdir()) / f"re1-wine-{os.getuid()}-{owner}-{slot}.lock"
                handle = path.open('a')
                try:
                    fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    handle.close()
                    continue
                locks.callback(handle.close)
                break
            else:
                raise RuntimeError('This worktree already has two runtime tests active')
            running = active_game_processes()
            if len(running) >= 4:
                raise RuntimeError(f'Four RE1 sessions are already active: {running}; wait without terminating them')
            return function(*args, **kwargs)
    return guarded


def stop_owned_test_processes(output, environment):
    # Wine can leave a crash debugger after its launcher exits. Only signal
    # known test executables in this exact output directory AND Wine prefix.
    prefix = environment.get('WINEPREFIX', '')
    for proc in Path('/proc').iterdir():
        if not proc.name.isdigit():
            continue
        try:
            if (proc / 'cwd').resolve() != output.resolve():
                continue
            fields = (proc / 'environ').read_bytes().split(b'\0')
            if ('WINEPREFIX=' + prefix).encode() not in fields:
                continue
            argv = (proc / 'cmdline').read_bytes().split(b'\0')
            name = argv[0].decode(errors='replace').replace('\\', '/').rsplit('/', 1)[-1].lower()
            if name in ('residentevil.exe', 'winedbg', 'winedbg.exe'):
                os.kill(int(proc.name), signal.SIGTERM)
        except (FileNotFoundError, PermissionError, ProcessLookupError):
            continue


def install_room_fixture(mesh, mod, mesh_name):
    """Copy one frozen room without shared texture filenames clobbering others.

    OBJ bytes remain unchanged for navigation revision checks. Only copied
    material references gain a material-specific texture filename.
    """
    mod.mkdir(parents=True,exist_ok=True)
    atomic_copy2(mesh,mod/(mesh_name+mesh.suffix))
    for suffix in ('.proj','.cameras','.stairs','.layout','.lights','.r1m'):
        source=mesh.with_suffix(suffix)
        if source.exists() and suffix!=mesh.suffix:atomic_copy2(source,mod/(mesh_name+suffix))
    if mesh.suffix=='.r1m':return   # a packed room carries its materials; textures come from the library
    for line in mesh.read_text().splitlines():
        if not line.startswith('mtllib '):continue
        name=line.split(maxsplit=1)[1]
        if Path(name).name!=name or "\\" in name:raise ValueError('Unsafe material path')
        material=mesh.parent/name;lines=[]
        for entry in material.read_text().splitlines():
            if entry.startswith('map_Kd '):
                texture=entry.split(maxsplit=1)[1]
                if Path(texture).name!=texture or "\\" in texture:raise ValueError('Unsafe texture path')
                target=material.stem+'-'+texture
                atomic_copy2(mesh.parent/texture,mod/target)
                companion=mesh.parent/(texture+'.r1p')
                if companion.is_file():
                    atomic_copy2(companion,mod/(target+'.r1p'))
                entry='map_Kd '+target
            lines.append(entry)
        text='\n'.join(lines)+'\n';destination=mod/name
        if destination.exists() and destination.read_text()!=text:
            raise ValueError(f'Conflicting material dependency: {name}')
        destination.write_text(text)


def display_block():
    """[Display] keys for the scenario's config.ini. RE1_SCENARIO_DISPLAY="Width=1920;SMAA=1;..."
    overrides or adds keys, so a scenario can run with the player's own display settings."""
    keys = [('FullScreen', '0'), ('Width', '854'), ('Height', '480'), ('BitDepth', '32'), ('VSync', '1')]
    for item in os.environ.get('RE1_SCENARIO_DISPLAY', '').split(';'):
        if '=' not in item:
            continue
        name, value = item.split('=', 1)
        keys = [(k, value if k == name.strip() else v) for k, v in keys]
        if name.strip() not in dict(keys):
            keys.append((name.strip(), value))
    return ''.join(f'{k}={v}\n' for k, v in keys)


@bounded_game_sessions
def run(executable, assets, mesh, output, timeout=150, target_room=0x18, stage=1, character="chris",
        extra_mods=(), hold_until=None, extra_env=None, gameplay_driver=None, modern_camera=False):
    """Load `mesh` for (stage, target_room) through the debug menu.

    The three original scenarios (stage 1 rooms 0x18, 0x0B, 0x06) also require
    a camera transition and, for the storeroom, the item-box menu; any other
    room passes when its mesh loads and the player is placed.
    """
    if not (assets / "USA" / f"Stage{stage}").is_dir():
        raise ValueError("Assets must name the parent containing USA/StageN")
    # The mesh file's last digit is the character variant (0 Chris, 1 Jill).
    variant = 1 if character == "jill" else 0
    mesh_name = f"room{stage}{target_room:02x}{variant}"
    scripted = stage == 1 and target_room in (0x18, 0x0B, 0x06)
    required = ("mesh_loaded",) + (("camera_transition",) if scripted else ()) + (
        ("menu_opened", "menu_closed") if (stage == 1 and target_room == 0x18) else ()
    )
    if gameplay_driver is not None:
        required = ("mesh_loaded",)
    if output.exists():
        raise ValueError("Use a fresh output directory to prevent stale test evidence")
    output.mkdir(parents=True)
    atomic_copy2(executable, output / "residentevil.exe")
    mod = output / "mods" / f"Stage{stage}"
    install_room_fixture(mesh,mod,mesh_name)
    if gameplay_driver is not None and hasattr(gameplay_driver,"prepare"):
        gameplay_driver.prepare(output)
    asset_win = "Z:" + str(assets.resolve()).replace("/", "\\")
    # Further mod roots (an HD background pack, ...) rank after the mesh mod.
    mods = ";".join(["mods"] + ["Z:" + str(Path(m).resolve()).replace("/", "\\") for m in extra_mods])
    (output / "config.ini").write_text(
        f"[Display]\n{display_block()}[Assets]\nPath={asset_win}\nVersion=USA\nMods={mods}\n[Save]\nPath=saves\n[Game]\nMode=OG\nSkipUnskippableFmv=1\nSkipDoorAnimations=1\nModernCamera={int(modern_camera)}\n{os.environ.get('RE1_SCENARIO_GAME', '').replace(';', chr(10))}\n[Debug]\nEnableDebug=1\n"
    )
    keys = [
        (13, 1000, 150),
        (13, 5000, 150),
        (67, 8000, 150),
        (67, 11000, 150),
        (13, 14000, 150),
        (13, 18000, 150),
        (13, 22000, 150),
        (13, 26000, 150),
    ]
    # Continue normal title/movie/dialogue confirmation during slow startup;
    # debug-menu keys are armed separately after the gameplay handshake.
    keys += [(key,30000+i*5000+offset,150) for i in range(50)
             for key,offset in [(13,0),(67,1800)]]
    command_id = 0

    def send_keys(sequence):
        nonlocal command_id
        command_id += 1
        if len(sequence) > 128:
            raise ValueError("Input sequence exceeds engine limit")
        text = (
            ",".join(f"{vk}:{start}-{duration}" for vk, start, duration in sequence)
            + f"\n#{command_id}\n"
        )
        temp = output / "test-keys.tmp"
        temp.write_text(text)
        temp.replace(output / "test-keys.txt")

    send_keys(keys)
    env = dict(
        os.environ,
        RE1_DEBUGLOG="2",   # log plus the Room3D transition trace
        RE1_TEST_BACKGROUND="1",
        WINEDEBUG="-all",
        RE1_TEST_KEYS_FILE="test-keys.txt",
    )
    env.update(extra_env or {})
    # On hybrid laptops, Wine otherwise follows the Intel desktop renderer.
    # Select PRIME offload per process; never change the system GPU mode.
    gpu = env.get("RE1_TEST_GPU", "nvidia" if Path("/proc/driver/nvidia/version").exists() else "software")
    if gpu == "nvidia":
        env.update(__NV_PRIME_RENDER_OFFLOAD="1", __GLX_VENDOR_LIBRARY_NAME="nvidia",
                   __VK_LAYER_NV_optimus="NVIDIA_only")
        env.pop("LIBGL_ALWAYS_SOFTWARE", None)
        env.pop("GALLIUM_DRIVER", None)
    elif gpu == "software":
        env.update(LIBGL_ALWAYS_SOFTWARE="1", GALLIUM_DRIVER="llvmpipe", LP_NUM_THREADS="2")
        env.pop("__NV_PRIME_RENDER_OFFLOAD", None)
        env.pop("__GLX_VENDOR_LIBRARY_NAME", None)
    else:
        raise ValueError("RE1_TEST_GPU must be nvidia or software")
    env.pop("RE1_TEST_KEYS", None)
    if env.get("RE1_GAMEPLAY_TEST_FILE") == "gameplay-command.txt":
        # Stop the opening event on its first gameplay tick. Waiting for the
        # debug-room handshake allowed boot dialogue input to advance into
        # another scripted room before the scenario driver could take control.
        (output / "gameplay-command.txt").write_text("0 -1 0 control\n")
    if env.get("RE1_GAMEPLAY_TEST_FILE"):
        env["RE1_GAMEPLAY_TEST_ROOM"] = f"{stage}:{target_room:02X}"
    valid_rooms = menu_rooms(stage)
    phase = "boot"
    menus_seen = 0
    placements_seen = 0
    rearmed = 0
    jill_chosen = False
    qa_capture_guard = hold_until == "[qa] done"
    qa_capture_complete = False
    qa_capture_deadline = None
    qa_capture_pending = []

    result = {}
    with (output / "wine.log").open("w") as stream:
        process = subprocess.Popen(
            ["wine", "./residentevil.exe"],
            cwd=output,
            env=env,
            stdout=stream,
            stderr=subprocess.STDOUT,
        )
        start = time.monotonic()
        last_size, quiet_since = -1, start
        try:
            while time.monotonic() - start < timeout and process.poll() is None:
                logpath = output / "re1_debug.log"
                log = logpath.read_text(errors="replace") if logpath.exists() else ""
                seen_variant = observed_target_variant(log, stage, target_room)
                if seen_variant is not None and seen_variant != variant:
                    requested = "Jill" if variant else "Chris"
                    selected = "Jill" if seen_variant else "Chris"
                    result["error"] = f"wrong character: requested {requested}, game selected {selected}"
                    result["observed_variant"] = seen_variant
                    break
                # crash.log also records recoverable first-chance Wine
                # exceptions. Wine's unhandled-fault report is the fatal gate.
                wine_text = (output / "wine.log").read_text(errors="replace")
                fatal = re.search(r"wine: Unhandled [^\n]*", wine_text)
                if fatal:
                    result["fatal_exception"] = fatal.group(0)
                    break
                if variant and not jill_chosen and "[CharSelection] Entered" in log:
                    send_keys(character_selection_keys())
                    jill_chosen = True
                # The initial room trace can precede title/character selection.
                # With fixture teardown enabled, wait for its actual gameplay
                # acknowledgment so expensive room loads cannot expire F1 input.
                boot_ready = ("[gameplay-test] seq=0 op=control" in log
                              if env.get("RE1_GAMEPLAY_TEST_FILE") == "gameplay-command.txt"
                              else "[room3d-test] stage=1" in log)
                if phase == "boot" and boot_ready:
                    if gameplay_driver is not None and controlled_start_room(log) == (stage, target_room):
                        # Some scenarios start in the requested room. Clear
                        # title keys and wait for its own mesh/room-stable
                        # trace; no debug-menu placement is needed.
                        send_keys([])
                        phase = "await_direct_mesh"
                    else:
                        # During the opening event, C advances dialogue. F1
                        # is retried until the debug menu reports opening.
                        send_keys(
                            [
                                (key, 100 + i * 1000 + offset, 150)
                                for i in range(60)
                                for key, offset in [(112, 0), (67, 500)]
                            ]
                        )
                        phase = "await_debug_menu"
                if qa_capture_guard and phase != "interaction" and qa_room_pass_started(log, stage, target_room):
                    send_keys([])
                    phase = "interaction"
                # Match the picker and placement to the latest menu opening,
                # including QA re-entry after a room script moves the player.
                openings = re.findall(r"\[debugmenu-test\] opened room=([0-9A-F]+)", log)
                opened = openings[-1] if len(openings) > menus_seen else None
                recent_menu = log[log.rfind("[debugmenu-test] opened room="):]
                picker = re.search(r"\[debugmenu-test\] room picker stage=(\d+) room=([0-9A-F]+)", recent_menu)
                if phase == "await_debug_menu" and opened:
                    menus_seen = len(openings)
                    placements_seen = placements(log)
                    send_keys([] if picker else [(13,500,250)])
                    phase = "await_picker"
                if phase == "await_picker" and picker:
                    current = int(picker.group(2), 16)
                    # RIGHT moves to the next stage; the room cursor keeps its
                    # index, clamped and stepped up past unavailable rooms.
                    stage_delta = stage - int(picker.group(1))
                    stage_presses = abs(stage_delta)
                    cursor = current
                    if stage_presses:
                        cursor = min(cursor, valid_rooms[-1])
                        cursor = next(r for r in valid_rooms if r >= cursor)
                    steps = valid_rooms.index(target_room) - valid_rooms.index(cursor)
                    key = 38 if steps >= 0 else 40
                    # Leave enough time for Wine frame stalls when entering
                    # the submenu. Short 90ms arrows could disappear between
                    # samples and silently leave the run in the wrong room.
                    t = 500
                    sequence = []
                    for _ in range(stage_presses):
                        sequence.append((39 if stage_delta>0 else 37, t, 220))
                        t += 600
                    for _ in range(abs(steps)):
                        sequence.append((key, t, 220))
                        t += 600
                    sequence.append((13, t + 300, 150))
                    send_keys(sequence)
                    phase = "await_mesh"
                observed = observations(log, target_room, stage, variant)
                if phase == "await_direct_mesh" and direct_start_ready(log, stage, target_room, variant):
                    send_keys([])
                    phase = "interaction"
                ready = (
                    observed["mesh_loaded"]
                    and observed["room_events"]
                    and not any(observed["room_events"][-1][3:])
                    and placements(log) > placements_seen
                )
                if phase == "await_mesh" and ready and (hold_until or gameplay_driver is not None):
                    send_keys([])
                    phase = "interaction"
                elif phase == "await_mesh" and ready:
                    send_keys(
                        [(38, 1500, 3000), (67, 5500, 150), (86, 8000, 150)]
                        if (stage == 1 and target_room == 0x18)
                        else [(38, 1500, 18000)]
                    )
                    phase = "interaction"
                result = observations(log, target_room, stage, variant)
                driver_done = gameplay_driver(output, log, send_keys) if gameplay_driver is not None and phase == "interaction" else False
                if hold_until:
                    if hold_until in log:
                        if not qa_capture_guard:
                            break
                        # QaMode can log done in the update that requests its
                        # final shot. Let the renderer finish before cleanup
                        # terminates Wine; an absent/truncated frame is a failure.
                        qa_capture_pending = pending_qa_captures(
                            output, log, env.get("RE1_QA_SOURCE", "")[:1] in ("1", "2"))
                        if not qa_capture_pending:
                            qa_capture_complete = True
                            break
                        if qa_capture_deadline is None:
                            qa_capture_deadline = time.monotonic() + 15
                        elif time.monotonic() >= qa_capture_deadline:
                            result["error"] = "QA captures incomplete 15 s after done"
                            break
                    # A hung or crashed game (Wine holds a faulted process
                    # for its debugger) stops writing its log: give up after
                    # three quiet minutes instead of the whole budget.
                    if len(log) != last_size:
                        last_size, quiet_since = len(log), time.monotonic()
                    elif time.monotonic() - quiet_since > 180:
                        result["error"] = "game stopped responding (log quiet for 180 s)"
                        break
                    # A room script can take the player elsewhere after the
                    # placement (the main hall's opening walks Chris to the
                    # dining room): once he is in control in another room,
                    # change rooms again.
                    rooms = re.findall(r"\[room3d-test\] stage=(\d+) room=([0-9A-F]+) camera=\d+ "
                                       r"menu=(\d) door=(\d) standalone=(\d)", log)
                    if (phase == "interaction" and rooms and rearmed < 3 and
                            "[qa] room" not in log and
                            (int(rooms[-1][0]), int(rooms[-1][1], 16)) != (stage, target_room) and
                            rooms[-1][2:] == ("0", "0", "0")):
                        rearmed += 1
                        send_keys([(key, 1500 + i * 1000 + offset, 150)
                                   for i in range(30) for key, offset in [(112, 0), (67, 500)]])
                        phase = "await_debug_menu"
                elif all(result[k] for k in required) and (driver_done if gameplay_driver is not None else (scripted or phase == "interaction" and time.monotonic() - start > 40)):
                    break
                time.sleep(0.5)
            result["mesh_sha256"] = hashlib.sha256(
                (mod / (mesh_name + mesh.suffix)).read_bytes()
            ).hexdigest()
            result["executable_sha256"] = hashlib.sha256(
                (output / "residentevil.exe").read_bytes()
            ).hexdigest()
            result["driver_phase"] = phase
            result["elapsed_seconds"] = round(time.monotonic() - start, 2)
            result["process_exit_before_cleanup"] = process.poll()
            if qa_capture_guard:
                result["qa_capture_complete"] = qa_capture_complete
                result["qa_capture_pending"] = qa_capture_pending
            result["passed"] = (not result.get("fatal_exception") and not result.get("error")
                                and all(result.get(k, False) for k in required)
                                and (gameplay_driver is None or driver_done)
                                and (not qa_capture_guard or qa_capture_complete))
            result["scope"] = (
                f"{mesh_name.upper()} smoke test: {', '.join(required)}; no visual fidelity, item transfer or save assertions"
            )
            result["stage"] = stage
            result["requested_gpu"] = gpu
            (output / "result.json").write_text(json.dumps(result, indent=2) + "\n")
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait()
            stop_owned_test_processes(output, env)
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--exe", type=Path, required=True)
    parser.add_argument("--assets", type=Path, required=True)
    parser.add_argument("--mesh", type=Path, required=True)
    parser.add_argument("--extra-mod", type=Path, action="append", default=[],
                        help="another mod root searched after the mesh mod (e.g. an HD pack)")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--room", type=lambda v: int(v, 16), default=0x18)
    parser.add_argument("--stage", type=int, default=1, help="RDT stage digit (ROOM<stage>xx0)")
    parser.add_argument("--character", choices=("chris", "jill"), default="chris",
                        help="new-game character; Jill loads the ROOMxxx1 variant mesh name")
    args = parser.parse_args()
    report = run(args.exe, args.assets, args.mesh, args.out, target_room=args.room, stage=args.stage,
                 character=args.character, extra_mods=args.extra_mod)
    print(json.dumps(report, indent=2))
    raise SystemExit(0 if report["passed"] else 1)
