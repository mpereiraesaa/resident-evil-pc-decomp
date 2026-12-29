from pathlib import Path
import subprocess
r=Path('/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp')
jobs=[['upscale', 'build/texgen/candidates/codex-tiger-mottled-brown-stone-v2-101320.png', '--out', 'assets/room3d-textures/codex-tiger-mottled-brown-stone-v2.png'], ['upscale', 'build/eagle-materials-current/materials/r1110-floor-ceramic-finish-imagegen-v4-init.png', '--out', 'assets/room3d-textures/r1110-floor-teal-medallion-v2-body.png']]
for i,args in enumerate(jobs):
 with (r/"build/tiger-materials-current"/("selected-upscale-"+str(i)+".log")).open("w")as stream:
  subprocess.run([str(r/"build/texgen-venv/bin/python"),str(r/"build/texgen/make_texture.py"),*args],cwd=r,stdout=stream,stderr=subprocess.STDOUT,check=True)
