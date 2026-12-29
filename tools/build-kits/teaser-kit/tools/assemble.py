#!/usr/bin/env python3
"""Teaser edit: grade + encode each shot (build/teaser/shots/), assemble the draft
(build/teaser/draft/), and build/master the audio bed.

EDL (build/teaser/edit/edl.json):
  {"shots": [{"name", "src" (take mkv, or "black" / "title"), "in", "dur",
              "sfx_gain_db" (in-game audio level, default 0, null = mute),
              "push" (optional digital push-in, e.g. 1.06), "status" ("clean"|"hall-test"|"placeholder")}],
   "music": [{"file", "at", "offset", "dur", "gain_db", "fade_out"}],
   "title": "...", "lufs": -9.5, "tp": -1.5}
"""
import json, subprocess, sys
from pathlib import Path

T = Path(__file__).resolve().parents[1]
REPO = T.parents[1]
SOUND = REPO / "assets/USA/Sound"
EDIT, SHOTS, DRAFT = T / "edit", T / "shots", T / "draft"
FONT = "/usr/share/fonts/truetype/noto/NotoSerifDisplay-Regular.ttf"
GRADE = ("eq=gamma={g}:contrast=1.07:saturation=0.9,"
         "colorbalance=rs=-0.02:bs=0.035:rm=0.01:rh=0.035:gh=0.01:bh=-0.03,"
         "vignette=angle=PI/5:mode=forward,noise=alls=3:allf=t+u")
TOYUV = "scale=out_color_matrix=bt709:out_range=tv:flags=lanczos+accurate_rnd+full_chroma_int,format=yuv420p"
H264 = ["-c:v", "libx264", "-preset", "slow", "-crf", "13", "-x264-params", "aq-mode=3:aq-strength=0.9", "-profile:v", "high", "-pix_fmt", "yuv420p",
        "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-r", "60"]


CUT = 0.0      # hard cuts are concatenated; only real transitions overlap


def timeline(edl):
    """Start of each shot when transitions overlap: a shot whose "trans" is
    {"type": xfade-transition, "dur": d} starts d seconds before the previous one ends."""
    starts, t = [], 0.0
    for i, s in enumerate(edl["shots"]):
        tr = s.get("trans")
        if i:
            t -= tr["dur"] if tr else CUT
        starts.append(round(t, 4))
        t += s["dur"]
    return starts, round(t, 4)


def run(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode:
        sys.exit(f"ffmpeg failed: {' '.join(map(str, cmd))[:400]}\n{r.stderr[-2000:]}")


def audio_of(src):
    return Path(src).parent / "audio-master.wav"


def video_filter(s, title):
    d = s["dur"]
    if s["src"] == "black":
        label = s.get("label")
        card = f"color=c=black:s=1920x1080:r=60:d={d},format=rgb24"
        if label:
            card += (f",drawtext=fontfile={FONT}:text='{label}':fontsize=40:fontcolor=0x9A9A9A:"
                     f"x=(w-text_w)/2:y=(h-text_h)/2")
        return card
    if s["src"] == "title":
        txt = title.replace(":", r"\:").replace("'", r"\'")
        return (f"color=c=black:s=1920x1080:r=60:d={d},format=rgb24,"
                f"drawtext=fontfile={FONT}:text='{txt}':fontsize=84:fontcolor=0xE8E2D6:"
                f"x=(w-text_w)/2:y=(h-text_h)/2-10:shadowcolor=0x5A0000:shadowx=0:shadowy=0:"
                f"alpha='if(lt(t,0.5),t/0.5,if(gt(t,{d}-1.2),max(0,({d}-t)/1.2),1))',"
                f"drawbox=x=(iw-760)/2:y=ih/2+62:w=760:h=2:color=0x8A1010@0.85:t=fill:"
                f"enable='between(t,0.3,{d}-0.9)'")
    v = f"trim=start={s['in']}:duration={d},setpts=PTS-STARTPTS,fps=60"
    push = s.get("push")
    if push:
        v += (f",scale=w='trunc(1920*(1+({push}-1)*t/{d})/2)*2':h=-2:eval=frame:flags=bicubic,"
              f"crop=1920:1080")
    v += "," + GRADE.format(g=s.get("gamma", 1.14))
    if s.get("fade_in"):
        v += f",fade=t=in:st=0:d={s['fade_in']}"
    return v


def shot_inputs(s):
    return [] if s["src"] in ("black", "title") else ["-i", s["src"]]


def render_shot(i, s, title):
    out_i = EDIT / f"{i:02d}-{s['name']}.mkv"          # graded intermediate (near lossless)
    vf = video_filter(s, title)
    if s["src"] in ("black", "title"):
        run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", vf, "-t", str(s["dur"]),
             "-c:v", "libx264rgb", "-preset", "veryfast", "-qp", "0", str(out_i)])
    else:
        run(["ffmpeg", "-v", "error", "-y", "-i", s["src"], "-vf", vf, "-t", str(s["dur"]),
             "-c:v", "libx264rgb", "-preset", "veryfast", "-qp", "0", str(out_i)])
    # Per-shot deliverable: graded, final encode, with its in-game audio (AAC 320k).
    out = SHOTS / f"{i:02d}-{s['name']}.mp4"
    cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(out_i)]
    if s["src"] not in ("black", "title"):
        cmd += ["-ss", str(s["in"]), "-t", str(s["dur"]), "-i", str(audio_of(s["src"])),
                "-map", "0:v", "-map", "1:a", "-c:a", "aac", "-b:a", "320k", "-ar", "48000"]
    cmd += ["-vf", TOYUV] + H264 + ["-movflags", "+faststart", str(out)]
    run(cmd)
    return out_i


def build_audio(edl, total):
    """Music bed + in-game SFX (footsteps, gunshots) ducking the music, then master."""
    inputs, chains, mus, sfx = [], [], [], []
    for k, m in enumerate(edl["music"]):
        inputs += ["-i", str(SOUND / m["file"])]
        fo = m.get("fade_out", 0.03)
        chains.append(
            f"[{len(inputs)//2-1}:a]aresample=48000:resampler=soxr,atrim=start={m.get('offset',0)}:duration={m['dur']},"
            f"asetpts=PTS-STARTPTS,afade=t=out:st={max(0, m['dur']-fo)}:d={fo},volume={m.get('gain_db',0)}dB,"
            f"pan=stereo|c0=c0|c1=c0,adelay={int(m['at']*1000)}|{int(m['at']*1000)+12},apad[m{k}]")
        mus.append(f"[m{k}]")
    starts, _ = timeline(edl)
    for i, s in enumerate(edl["shots"]):
        t = starts[i]
        nxt = edl["shots"][i + 1].get("trans") if i + 1 < len(edl["shots"]) else None
        fin = (s.get("trans") or {}).get("dur", 0.02) or 0.02
        fout = (nxt or {}).get("dur", 0.03) or 0.03
        g = s.get("sfx_gain_db", 0)
        if s["src"] not in ("black", "title") and g is not None:
            inputs += ["-i", str(audio_of(s["src"]))]
            chains.append(
                f"[{len(inputs)//2-1}:a]atrim=start={s['in']}:duration={s['dur']},asetpts=PTS-STARTPTS,"
                f"afade=t=in:d={fin},afade=t=out:st={max(0, s['dur']-fout)}:d={fout},volume={g}dB,"
                f"aformat=channel_layouts=stereo,adelay={int(t*1000)}|{int(t*1000)},apad[s{i}]")
            sfx.append(f"[s{i}]")
    chains.append(f"{''.join(mus)}amix=inputs={len(mus)}:normalize=0:duration=longest,atrim=duration={total}[mus]")
    chains.append(f"{''.join(sfx)}amix=inputs={len(sfx)}:normalize=0:duration=longest,atrim=duration={total},asplit[sfx][key]")
    # The music ducks under footsteps and gunshots so they read above it.
    chains.append("[mus][key]sidechaincompress=threshold=0.008:ratio=12:attack=3:release=220:makeup=1[duck]")
    chains.append(f"[duck][sfx]amix=inputs=2:normalize=0:weights='1 2.0',atrim=duration={total}[out]")
    raw = EDIT / "mix-raw.wav"
    run(["ffmpeg", "-v", "error", "-y"] + inputs + ["-filter_complex", ";".join(chains), "-map", "[out]",
                                                  "-c:a", "pcm_f32le", "-ar", "48000", str(raw)])
    master = EDIT / "mix-master.wav"
    r = subprocess.run([str(T / "tools/master_audio.sh"), str(raw), str(master), str(edl["lufs"]), str(edl["tp"])],
                       capture_output=True, text=True)
    print(r.stdout.strip())
    return master


def main():
    EDIT.mkdir(exist_ok=True); SHOTS.mkdir(exist_ok=True); DRAFT.mkdir(exist_ok=True)
    edl = json.loads((EDIT / "edl.json").read_text())
    parts = [render_shot(i, s, edl["title"]) for i, s in enumerate(edl["shots"])]
    starts, total = timeline(edl)
    master = build_audio(edl, total)
    cmd = ["ffmpeg", "-v", "error", "-y"]
    for p in parts:
        cmd += ["-i", str(p)]
    cmd += ["-i", str(master)]
    # Hard cuts: consecutive shots are concatenated into groups; groups are
    # joined with xfade transitions (dissolves, dips to black).
    groups = [[0]]
    for i in range(1, len(parts)):
        if edl["shots"][i].get("trans"):
            groups.append([i])
        else:
            groups[-1].append(i)
    chains, labels = [], []
    for g, members in enumerate(groups):
        pre = []
        for i in members:
            chains.append(f"[{i}:v]settb=AVTB,fps=60,setpts=N/60/TB[n{i}]")
            pre.append(f"[n{i}]")
        chains.append(f"{''.join(pre)}concat=n={len(members)}:v=1:a=0[g{g}]")
        labels.append(f"[g{g}]")
    prev, acc = labels[0], sum(edl["shots"][i]["dur"] for i in groups[0])
    for g in range(1, len(groups)):
        tr = edl["shots"][groups[g][0]]["trans"]
        off = acc - tr["dur"]
        chains.append(f"{prev}{labels[g]}xfade=transition={tr['type']}:duration={tr['dur']}:offset={off:.4f}[x{g}]")
        prev = f"[x{g}]"
        acc = off + sum(edl["shots"][i]["dur"] for i in groups[g])
    chains.append(f"{prev}{TOYUV}[v]")
    out = DRAFT / edl.get("output", "teaser-draft-v1.mp4")
    run(cmd + ["-filter_complex", ";".join(chains), "-map", "[v]", "-map", f"{len(parts)}:a"] + H264 +
        ["-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-t", str(total), "-movflags", "+faststart", str(out)])
    print("draft", out, "duration", total)


if __name__ == "__main__":
    main()
