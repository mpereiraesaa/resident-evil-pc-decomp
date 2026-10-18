#!/usr/bin/env python3
"""Asset-free native-size geometry diagnostics; these are not room/art acceptance views."""
import argparse
from pathlib import Path
import sys,tempfile
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'tools'))
from room3d_handmade import Mesh as Writer
from room3d_door_leaf import emit_closed_leaf
from room3d_render import Draw,Scene,Renderer,read_obj,SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True,exist_ok=True)
    light=np.array([.35,-.5,-.8]);light/=np.linalg.norm(light)
    def shade(point,normal):return (.25+.75*abs(float(np.dot(normal,light))),)*3
    for case in ['globe','leaf']:
        m=Writer('fixture',{'metal':{},'doorart.0':{}},shade)
        m.lines.append('# obj fixture '+case);m.set_group('door_0')
        if case=='globe':
            m.sphere((0,0,0),15,'metal',rings=24,segments=48,stretch=[.2,8.33,1],precision=3)
            poses=[('front',[0,0,-400]),('side',[200,0,-260]),('below',[100,150,-300])]
        else:
            panels=[dict(outer=[.1,.1,.4,.45],inner=[.15,.15,.35,.4],depth=25),
                    dict(outer=[.55,.55,.9,.9],inner=[.6,.6,.85,.85],depth=25)]
            emit_closed_leaf(m,(-700,1500,0),(1,0,0),(0,-1,0),1400,3000,'doorart.0',panels)
            poses=[('front',[0,0,-4000]),('side',[2800,150,-4800]),('back',[0,0,4000])]
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'fixture.obj';p.write_text('\n'.join(m.lines)+'\n');mesh=read_obj(p);n=len(mesh.positions)
            rgba=np.concatenate([mesh.colors,np.ones((n,3,1))],axis=-1)
            draw=Draw('white',True,True,False,0,mesh.positions,mesh.uvs,rgba,SOURCE_PROCEDURAL,
                      mesh.label,mesh.shell,materials=np.zeros(n))
            points=mesh.positions.reshape(-1,3);s=Scene('fixture',mesh,[draw],{'white':np.full((2,2,3),255)}, {},(points.min(0),points.max(0)))
            r=Renderer(s)
            try:
                for name,eye in poses:Image.fromarray(r.render(eye,[0,0,0],focal=220)).save(out/f'{case}-{name}.png')
            finally:r.release()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);render(p.parse_args().out)
