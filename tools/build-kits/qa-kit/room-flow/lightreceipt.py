"""lightreceipt.py ROOM TAG DATE INFO.json : write room3d/qa/ROOM<X>_LIGHTING_INSTALL_<DATE>.json.

Run from your worktree ($RF_W) after lightinstall.sh. Reads the installed files (both aliases and the
cache), the lab rig ($RF_S/l<room>), the Chris and Jill reviews ($RF_QA/lrev-<room>-<char>-<TAG>) and
INFO, a JSON object with: status, review, walks, limits, and optionally perf_note and cameras (the
camera id of each capture when they are not 0..N-1). Commit the receipt with the profile, publish,
and post its hashes to the other agents.
"""
import glob, hashlib, json, os, sys
import numpy as np
from PIL import Image

B = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
RF_S, RF_QA = os.environ['RF_S'], os.environ.get('RF_QA', f'{B}/qa/revisit')
r, tag, date, info = sys.argv[1].lower(), sys.argv[2], sys.argv[3], json.load(open(sys.argv[4]))


def sha(p): return hashlib.sha256(open(p, 'rb').read()).hexdigest()


def crop(im):
    im = im.convert('RGB'); w, h = im.size; c = h * 4 // 3
    return im.crop(((w - c) // 2, 0, (w - c) // 2 + c, h)) if w > c else im


def final(log): return [l for l in open(log, errors='replace') if l.startswith('[profile-frames]')][-1].split('ms: ')[1].strip()


def steps(log):
    t = open(log).read(); j = json.loads(t[t.index('{'):t.rindex('}') + 1])
    return f"{j['scenario_steps_completed']}/{j['scenario_steps']}"


R = 'ROOM' + r.upper(); a = 'room' + r[:3] + '1'; S = f'{RF_S}/l{r}'; D = f'{B}/room3d-playtest/mods/Stage{r[0]}'
cache = os.listdir(S + '/cache')[0]; files = {}
for n in ('room' + r, a):
    for ext in ('.lights', '.lighting.json'): files[f'build/room3d-playtest/mods/Stage{r[0]}/{n}{ext}'] = sha(f'{D}/{n}{ext}')
files[f'build/room3d-playtest/lighting-cache/{cache}'] = sha(f'{B}/room3d-playtest/lighting-cache/{cache}')
means = []; cams = info.get('cameras')
for k, f in enumerate(sorted(glob.glob(f'{RF_QA}/lrev-{r}-chris-{tag}/session/gameplay-*.ppm'))):
    c = cams[k] if cams else k
    o = f'{B}/room3d-evidence/room{r}/camera{c}-original.png'
    entry = dict(camera=c, native=[round(float(v), 1) for v in np.asarray(crop(Image.open(f))).reshape(-1, 3).mean(0)])
    if os.path.exists(o): entry['original'] = [round(float(v), 1) for v in np.asarray(Image.open(o).convert('RGB')).reshape(-1, 3).mean(0)]
    means.append(entry)
rev = {ch: {"commands": steps(f'{RF_QA}/lrev-{r}-{ch}-{tag}.log'),
            "final_presented": final(f'{RF_QA}/lrev-{r}-{ch}-{tag}/session/re1_debug.log')} for ch in ('chris', 'jill')}
if 'perf_note' in info: rev['note'] = info['perf_note']
rec = {"status": info['status'], "room": f"{R}/{R[:-1]}1", "profile": f"room3d/lighting/{R}.toml",
       "profile_sha256": sha(f'room3d/lighting/{R}.toml'),
       "sources": len(open(f'{S}/room{r}.lights').read().split('\nlight ')) - 1, "files": files,
       "owner_obj_sha256": sha(f'{D}/room{r}.obj'), "executable_sha256": sha(f'{B}/room3d-playtest/residentevil.exe'),
       "native_review": {"method": "lightreview.sh: check_modern_gameplay_runtime.py, modern camera, RE1_QA=1, fixed-view per camera inspected 4 s then captured, RE1_QA_WAIT_LIGHTING=1", **rev},
       "camera_means_4x3_crop_chris": means, "walks": info['walks'], "review": info['review'], "limits": info['limits']}
out = f'room3d/qa/{R}_LIGHTING_INSTALL_{date}.json'; open(out, 'w').write(json.dumps(rec, indent=1) + '\n')
print(out, rec['sources'], rev)
