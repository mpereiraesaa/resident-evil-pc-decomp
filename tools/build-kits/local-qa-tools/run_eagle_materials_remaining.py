from pathlib import Path
import subprocess,json
r=Path('/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp')
jobs=[['generate', 'r1110-velvet-blue-v4', '--seed', '111110', '--seeds', '1', '--ref', 'build/eagle-materials-current/refs/velvet-capcom-1.png', '--lift', '12', '--prompt', 'short pile matte navy velour suede surface, soft random upright fuzz, extremely fine soft flecks, subtle mottled nap, no visible weave, flat diffuse base color, uniform neutral illumination', '--negative', ', woven threads, twill, ribs, corduroy, stripes, grooves, scratches, planks, folds, seams, buttons'], ['upscale', 'build/texgen/candidates/r1110-orb-mineral-v1-111201.png', '--out', 'assets/room3d-textures/r1110-orb-mineral-v1.png']]
for i,args in enumerate(jobs):
 with (r/"build/eagle-materials-current"/("remaining-material-job-"+str(i)+".log")).open("w")as stream:
  subprocess.run(['/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/texgen-venv/bin/python','/home/manuel/personal/ing_pereira/engineering/resident-evil-pc-decomp/build/texgen/make_texture.py',*args],cwd=r,stdout=stream,stderr=subprocess.STDOUT,check=True)
