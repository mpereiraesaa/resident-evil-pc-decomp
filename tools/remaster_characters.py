#!/usr/bin/env python3
"""The character remaster pipeline for every human model, in one place.

Per model (CAST below) it runs, in order:
  export    the game's own per-part OBJ export (model viewer with
            RE1_ENTITY_OBJ_EXPORT_DIR; wine, one GPU lease per model)
  gameready the skinned body (tools/proto_skinned_entity.py): --body smooth
            (default) keeps the original parts, subdivided, with their own
            paint; --body weld remeshes them into one skin
  shape     the HD body shape (tools/body_shape_transfer.py; women, weld only)
  sculpt    the modelled face (tools/sculpt_chris.py; the S.T.A.R.S.)
  install   copy the final .r1skin (and Chris's hand/weapon meshes) into an
            RE1_HD_MODELS_DIR folder

Outputs stay private under --work (default build/skin-proto/batch): they are
made from the game's assets and the user's own HD extraction and are never
committed. Stages already done are skipped unless --force.

    remaster_characters.py --stages export gameready shape sculpt install \\
        --models jill rebecca                     # installs into assets/hd-models
"""
from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
ROOT = Path(os.environ.get("RE1_ROOT", "/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp"))
VENV = ROOT / "build/skin-proto-venv/bin/python"
REFS = ROOT.parent / "rehd_mods/build/model_catalog"

JILL_BODY = ["body", "leg", "sholder"]
REBECCA_BODY = ["body_nuno@1.08:2", "innner_zubon"]        # the shirt tails hang over the hips
WOMAN = dict(bust=0.12, buttocks=0.15)

# name: (EMD file, model viewer selector, HD reference, body materials, shape)
CAST = {
    "chris":          ("Char10.emd", "0", "pl00", None, None),
    "jill":           ("CHAR11.EMD", "1", "pl01", JILL_BODY, WOMAN),
    "barry-player":   ("CHAR12.EMD", "2", "pl02", None, None),
    "rebecca-player": ("CHAR13.EMD", "3", "pl03", REBECCA_BODY, WOMAN),
    "chris-story":    ("EM1020.EMD", "36", "pl00", None, None),
    "jill-story":     ("EM1021.EMD", "37", "pl01", JILL_BODY, WOMAN),
    "barry":          ("EM1022.EMD", "38", "pl02", None, None),
    "rebecca":        ("EM1023.EMD", "39", "pl03", REBECCA_BODY, WOMAN),
    "wesker":         ("EM1024.EMD", "40", "pl04", None, None),
    "kenneth":        ("EM1025.EMD", "41", None, None, None),
    "forest":         ("EM1026.EMD", "42", None, None, None),
    "richard":        ("EM1027.EMD", "43", None, None, None),
    "enrico":         ("EM1028.EMD", "44", None, None, None),
    "barry-dying":    ("EM102A.EMD", "46", None, None, None),
    "zombie":         ("Em1000.emd", "4", None, None, None),
    "zombie-naked":   ("Em1001.emd", "5", None, None, None),
    "zombie-green":   ("Em1011.emd", "21", None, None, None),
    "zombie-j":       ("EM1100.EMD", "j:4", None, None, None),
    "zombie-naked-j": ("EM1101.EMD", "j:5", None, None, None),
    "zombie-green-j": ("EM1111.EMD", "j:21", None, None, None),
}


# the speaking cast: sculpt_chris.CHARACTERS has their mouths and eyes
FACES = {"char10", "char11", "char12", "char13", "em1020", "em1021", "em1022", "em1023", "em1024",
         "em1027", "em1028", "em102a"}


def stem_of(name):
    return Path(CAST[name][0]).stem.lower()


def run(cmd, log):
    with open(log, "w") as f:
        r = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, cwd=REPO)
    if r.returncode:
        raise SystemExit(f"failed ({r.returncode}): {' '.join(map(str, cmd))} - see {log}")


def software(tool, *args):
    """A tool on llvmpipe through the software runner (no GPU lease)."""
    return [VENV, "tools/run_software_room_tool.py", "--root", REPO, f"tools/{tool}", *args]


def export(names, work, exe, prefix):
    out = work / "export"
    out.mkdir(parents=True, exist_ok=True)
    play = work / "play"
    play.mkdir(exist_ok=True)
    for n in names:
        d = play / f"export-{n}"
        shutil.rmtree(d, ignore_errors=True)
        for sub in ("saves", "lighting-cache", "texture-cache"):
            (d / sub).mkdir(parents=True)
        shutil.copy(exe, d / "residentevil.exe")
        template = ROOT / "build/skin-proto/play"                 # private config.ini + smaa
        for item in ("config.ini", "smaa"):
            if (template / item).exists():
                (d / item).symlink_to(template / item)
        env = dict(os.environ, WINEPREFIX=str(prefix), WINEDEBUG="-all", RE1_MODEL_VIEW=CAST[n][1],
                   RE1_MODEL_VIEW_STILL="1", RE1_MODEL_VIEW_EXIT_FRAMES="40",
                   RE1_ENTITY_OBJ_EXPORT_DIR="Z:" + str(out).replace("/", "\\"))
        with open(d / "run.log", "w") as f:
            subprocess.run(["flock", ROOT / "build/texgen/gpu.lock", "timeout", "120", "wine", "residentevil.exe"],
                           cwd=d, env=env, stdout=f, stderr=subprocess.STDOUT)
        print("export", n, len(list(out.glob(f"{stem_of(n)}_*_source.obj"))), "parts")
        shutil.rmtree(d, ignore_errors=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--stages", nargs="+", default=["gameready", "shape", "sculpt", "install"],
                    choices=["export", "gameready", "shape", "sculpt", "install"])
    ap.add_argument("--models", nargs="+", default=sorted(CAST), help=f"any of: {' '.join(sorted(CAST))}")
    ap.add_argument("--work", type=Path, default=ROOT / "build/skin-proto/batch")
    ap.add_argument("--install-dir", type=Path, default=ROOT / "assets/hd-models")
    ap.add_argument("--exe", type=Path, default=REPO / "build/windows-cross/residentevil.exe")
    ap.add_argument("--prefix", type=Path, default=ROOT / "build/wine-prefix-sculpt")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--body", default="smooth", choices=("smooth", "weld"))
    args = ap.parse_args()
    bad = set(args.models) - set(CAST)
    if bad:
        raise SystemExit(f"unknown models {sorted(bad)}")
    work = args.work
    if "export" in args.stages:
        export(args.models, work, args.exe, args.prefix)
    for n in args.models:
        emd, _, ref, materials, shape = CAST[n]
        st = stem_of(n)
        d = work / st
        d.mkdir(parents=True, exist_ok=True)
        emd_path = ROOT / "assets/USA/Enemy" / emd
        glb = REFS / f"arc__pl__{ref}/model/pl/{ref}/{ref}.glb" if ref else None
        gameready = d / f"{st}-gameready.pkl"
        shaped = d / f"{st}-shaped.pkl"
        if "gameready" in args.stages and (args.force or not gameready.exists()):
            run(software("proto_skinned_entity.py", "--emd", emd_path, "--out", d, "--stage", "gameready",
                         "--engine-export", work / "export", "--body", args.body, "--parts-dir", args.install_dir,
                         *(["--rebuild"] if args.force else [])), d / "gameready.log")
        if args.body == "smooth" and shaped.exists():
            shaped.unlink()                       # a welded body's shape does not fit the parts
        if "shape" in args.stages and materials and args.body == "weld" and (args.force or not shaped.exists()):
            run(software("body_shape_transfer.py", "--emd", emd_path, "--gameready", gameready, "--reference", glb,
                         "--materials", *materials, "--bust", str(shape["bust"]), "--buttocks", str(shape["buttocks"]),
                         "--out", shaped, "--preview", d / f"{st}-shape.png", "--pages", ROOT / "mods/latino"),
                d / "shape.log")
        source = shaped if shaped.exists() and materials else gameready
        sculpted = d / "sculpt" / f"{st}.r1skin"
        if "sculpt" in args.stages and st in FACES and (args.force or not sculpted.exists()):
            (d / "sculpt").mkdir(exist_ok=True)
            extra = []
            if st == "char10" and (work / "export-weapons").exists():
                extra = ["--weapon-export", work / "export-weapons"]
            run(software("sculpt_chris.py", "--emd", emd_path, "--gameready", source, *(["--reference", glb] if ref else []),
                         "--export-dir", work / "export", "--pages", ROOT / "mods/latino", "--out", d / "sculpt", *extra),
                d / "sculpt.log")
        if "install" in args.stages:
            args.install_dir.mkdir(parents=True, exist_ok=True)
            final = sculpted if sculpted.exists() else d / f"{st}.r1skin"
            if not final.exists():
                print("install", n, "nothing built yet")
                continue
            shutil.copy(final, args.install_dir / f"{st}.r1skin")
            for mesh in (d / "sculpt").glob("*.r1mesh") if (d / "sculpt").exists() else []:
                shutil.copy(mesh, args.install_dir / mesh.name)
            print("install", n, final.relative_to(work))


if __name__ == "__main__":
    main()
