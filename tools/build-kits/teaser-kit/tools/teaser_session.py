#!/usr/bin/env python3
"""Teaser capture session: one private game run with a scripted shot.

Reuses the repository's runtime harness (tools/check_room3d_runtime.py: boot,
character select, debug-menu room change, key-file input) and the gameplay
fixture commands (src/game/ModernGameplayTest.cpp via RE1_GAMEPLAY_TEST_FILE),
without editing either: the session config is rewritten to the teaser
resolution through a local wrapper of Path.write_text.

Isolation: private Wine prefix (build/teaser/wineprefix), private session
folder, private lighting/texture caches, a private PulseAudio null sink
(game audio never reaches the speakers or another agent's recording).
The installed play folder's mods are only READ (as a mod root).

Shot JSON: list of steps, as tools/check_modern_gameplay_runtime.py, plus
  {"wait_ready": true}            wait for modern lighting + texture stream of this room
  {"record": seconds}             start video (x11grab) + audio (parecord float32) for N s
  {"after": s}                    as usual, seconds since the previous step
Run it under the GPU lock:
  flock build/texgen/gpu.lock python3 teaser_session.py --shot shot.json --out build/teaser/test/run1
"""
import argparse, json, os, re, signal, subprocess, sys, time
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))
import check_room3d_runtime as harness  # noqa: E402

TEASER = REPO / "build" / "teaser"
PLAY = REPO / "build" / "room3d-playtest"
SINK = "re1_teaser"


def win(path):
    return "Z:" + str(Path(path).resolve()).replace("/", "\\")


def game_pid(out):
    for pid in harness.active_game_processes():
        try:
            if Path(f"/proc/{pid}/cwd").resolve() == out.resolve():
                return pid
        except OSError:
            pass
    return None


def window_of(pid):
    try:
        ids = subprocess.run(["xdotool", "search", "--pid", str(pid)], capture_output=True, text=True).stdout.split()
    except OSError:
        return None
    best = None
    for wid in ids:
        info = subprocess.run(["xwininfo", "-id", wid], capture_output=True, text=True).stdout
        g = {k: int(v) for k, v in re.findall(r"(Absolute upper-left [XY]|Width|Height):\s+(-?\d+)", info)}
        if g.get("Width", 0) >= 640 and "IsViewable" in info:
            best = (wid, g["Absolute upper-left X"], g["Absolute upper-left Y"], g["Width"], g["Height"])
    return best


class ShotDriver:
    """Sequential shot steps. Commands always target the current room
    (stage -1), are acknowledged through the log, and are skipped after
    10 s without an acknowledgement (never hang the GPU session)."""
    def __init__(self, steps, out, log_lines):
        self.steps, self.out, self.notes = steps, out, log_lines
        self.index, self.seq = 0, 0
        self.start = None
        self.pending = None          # (seq, since)
        self.recorders = []
        self.record_until = None
        self.ready_since = None

    def prepare(self, out):
        pass

    def note(self, text):
        line = f"{time.strftime('%H:%M:%S')} {text}"
        print(line, flush=True)
        self.notes.append(line)

    def start_recording(self, seconds, log):
        pid = game_pid(self.out)
        w = window_of(pid) if pid else None
        if not w:
            self.note(f"no game window found (pid {pid}); not recording")
            return
        wid, x, y, width, height = w
        subprocess.run(["wmctrl", "-i", "-r", wid, "-b", "add,above"])
        self.note(f"window {wid} at {x},{y} {width}x{height}; recording {seconds}s")
        rec = self.out / "rec"
        rec.mkdir(exist_ok=True)
        # Lossless master: x11grab 60 fps, libx264rgb qp 0 (RGB, no chroma loss).
        video = subprocess.Popen(
            ["ffmpeg", "-hide_banner", "-loglevel", "warning", "-y", "-f", "x11grab", "-draw_mouse", "0",
             "-framerate", "60", "-video_size", f"{width}x{height}", "-i", f"{os.environ['DISPLAY']}+{x},{y}",
             "-t", str(seconds), "-c:v", "libx264rgb", "-preset", "ultrafast", "-qp", "0",
             str(rec / "video-master.mkv")],
            stdin=subprocess.DEVNULL, stdout=open(rec / "ffmpeg-video.log", "w"), stderr=subprocess.STDOUT)
        audio = subprocess.Popen(
            ["parecord", "-d", f"{SINK}.monitor", "--format=float32le", "--rate=48000", "--channels=2",
             "--file-format=wav", "--latency-msec=20", str(rec / "audio-master.wav")],
            stdin=subprocess.DEVNULL, stdout=open(rec / "parecord.log", "w"), stderr=subprocess.STDOUT)
        self.recorders = [video, audio]
        self.record_until = time.monotonic() + seconds + 0.3
        self.note(f"record start log_offset={len(log)}")

    def __call__(self, out, log, send_keys):
        now = time.monotonic()
        if self.start is None:
            self.start = now
        if self.record_until and now >= self.record_until:
            self.recorders[0].wait(timeout=15)
            self.recorders[1].send_signal(signal.SIGINT)
            self.recorders[1].wait(timeout=5)
            self.record_until = None
            self.note("record stop")
        if self.pending:
            seq, since = self.pending
            if f"[gameplay-test] seq={seq} " in log or f"[gameplay-test] rejected seq={seq} " in log:
                self.pending = None
                self.start = now
            elif now - since > 10:
                self.note(f"command seq={seq} not acknowledged in 10 s; skipped")
                self.pending = None
                self.start = now
            return False
        if self.ready_since is not None:
            # The latest lighting preparation (it may precede the placement when
            # the debug jump re-enters the boot room) and a texture stream
            # finished after the placement.
            # Anchor on the latest room mesh load (a debug jump that re-enters
            # the boot room reloads nothing; a door arrival reloads the mesh):
            # the latest lighting preparation must be ready and a texture
            # stream must have finished after that load.
            loaded = log.rfind("[room3d] loaded ")
            queued = log.rfind("[modern-light] background preparation queued")
            lit = queued >= 0 and "[modern-light] background preparation ready" in log[queued:]
            if lit and "[room3d] texture stream ready" in log[max(loaded, 0):]:
                self.note(f"room lighting + textures ready after {now - self.ready_since:.1f} s")
                self.ready_since = None
                self.start = now
            elif now - self.ready_since > 150:
                self.note("ready wait timed out (150 s); continuing")
                self.ready_since = None
                self.start = now
            return False
        if self.index >= len(self.steps):
            return self.record_until is None and now - self.start > 1
        step = self.steps[self.index]
        if now - self.start < step.get("after", 0):
            return False
        self.index += 1
        self.start = now
        if step.get("wait_ready"):
            self.ready_since = now
            self.note("waiting for lighting + textures")
        if "record" in step:
            self.start_recording(step["record"], log)
        if "keys" in step:
            send_keys(step["keys"])
        if "command" in step:
            self.seq += 1
            p = out / "gameplay-command.txt"
            tmp = p.with_suffix(".tmp")
            tmp.write_text(f"{self.seq} -1 0 {step['command']}\n")
            tmp.replace(p)
            self.pending = (self.seq, now)
        return False


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--shot", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--stage", type=int, default=1)
    ap.add_argument("--room", type=lambda s: int(s, 16), default=0x06)
    ap.add_argument("--width", type=int, default=1920)
    ap.add_argument("--height", type=int, default=1080)
    ap.add_argument("--fixed", action="store_true", help="original fixed cameras (ModernCamera=0)")
    ap.add_argument("--timeout", type=int, default=420)
    a = ap.parse_args()

    steps = json.loads(a.shot.read_text())
    stage, room = a.stage, a.room
    mesh = PLAY / "mods" / f"Stage{stage}" / f"room{stage}{room:02x}0.obj"
    exe = PLAY / "residentevil.exe"

    # Session config at teaser resolution (the harness writes 854x480).
    original = Path.write_text
    display = (f"[Display]\nFullScreen=0\nWidth={a.width}\nHeight={a.height}\nBitDepth=32\nVSync=1\n"
               f"SMAA=1\nFrameInterpolation=1\nWidescreen=1\n")

    def write_text(self, data, *args, **kw):
        if self.name == "config.ini" and "Width=854" in data:
            data = re.sub(r"\[Display\]\n.*?VSync=1\n", lambda m: display, data, flags=re.S)
        return original(self, data, *args, **kw)
    Path.write_text = write_text

    module = subprocess.run(["pactl", "load-module", "module-null-sink", f"sink_name={SINK}",
                             "rate=48000", "format=float32le", "channels=2",
                             "sink_properties=device.description=RE1-teaser-capture"],
                            capture_output=True, text=True, check=True).stdout.strip()
    notes = [f"null sink module {module}"]
    try:
        os.environ.update({
            "WINEPREFIX": str(TEASER / "wineprefix"),
            "RE1_GAMEPLAY_TEST_FILE": "gameplay-command.txt",
            "RE1_HD_MODELS": "1",
            "RE1_HD_MODELS_DIR": str(REPO / "tools/data/entity_mesh_replacements"),
            "RE1_LIGHTING_CACHE_DIR": win(TEASER / "cache/lighting"),
            "RE1_TEXTURE_CACHE_DIR": win(TEASER / "cache/texture"),
            "RE1_TEST_FPS": "1",
            "RE1_PROFILE": "1",
            "PULSE_SINK": SINK,
        })
        driver = ShotDriver(steps, a.out, notes)
        result = harness.run(exe, REPO / "assets", mesh, a.out, timeout=a.timeout, target_room=room, stage=stage,
                             character="chris", gameplay_driver=driver, modern_camera=not a.fixed,
                             extra_mods=[PLAY / "mods", REPO / "assets/hd-backgrounds", REPO / "build/hd-graphics"])
        for r in driver.recorders:
            if r.poll() is None:
                r.send_signal(signal.SIGINT)
                r.wait(timeout=10)
        result["steps_completed"] = f"{driver.index}/{len(steps)}"
        result["notes"] = notes
        (a.out / "teaser-result.json").write_text(json.dumps(result, indent=2) + "\n")
        print(json.dumps({k: result.get(k) for k in ("passed", "elapsed_seconds", "steps_completed", "fatal_exception")}))
    finally:
        Path.write_text = original
        subprocess.run(["pactl", "unload-module", module])


if __name__ == "__main__":
    main()
