"""Asset-free native views of a joined, tapered elliptical pipe."""
from pathlib import Path
import argparse
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_handmade import Mesh
from room3d_pipe import emit_swept_pipe
from room3d_render import Draw, Scene, Renderer, read_obj, SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True, exist_ok=True)
    yy,xx=np.mgrid[:64,:64]
    glint=.25+.75*np.exp(-((yy-18)/8)**2)
    textures={'metal':(glint[...,None]*np.array([220,170,80])).astype('uint8')}
    mat=dict(tile=(320,120),static_light=1,sampler='linear_wrap',
             leaf=((-20,-40,0),(1,0,0),(0,1,0),320,120))
    m=Mesh('fixture',{'metal':mat},lambda p,n:(.35+.65*max(0,n[2]),)*3)
    emit_swept_pipe(m,dict(**{'from':[0,0,-100],'via':[[0,0,0],[20,-30,80],[120,-20,100]],'to':[300,30,100]},
        radii=[[25,25],[25,25],[35,22],[25,14],[10,8]],segments=48,sweep_up=[0,0,1]),'metal')
    with tempfile.TemporaryDirectory()as tmp:
        path=Path(tmp)/'fixture.obj';path.write_text('\n'.join(m.lines)+'\n')
        obj=read_obj(path);draws=[];materials=sorted(set(obj.material))
        for i,material in enumerate(materials):
            mask=np.asarray(obj.material)==material;n=int(mask.sum())
            rgba=np.concatenate([obj.colors[mask],np.ones((n,3,1))],axis=-1)
            draws.append(Draw(material,True,True,False,0,obj.positions[mask],obj.uvs[mask],rgba,
                              SOURCE_PROCEDURAL,obj.label[mask],obj.shell[mask],materials=np.full(n,i)))
        points=obj.positions.reshape(-1,3)
        scene=Scene('fixture',obj,draws,textures,{},(points.min(0),points.max(0)))
        r=Renderer(scene)
        try:
            views=[('front',[100,-10,500],[130,0,30],220),
                   ('back',[100,-10,-500],[130,0,30],220),
                   ('side',[550,-80,210],[100,0,30],220),
                   ('below',[100,350,400],[100,0,30],220)]
            for name,eye,target,focal in views:
                Image.fromarray(r.render(eye,target,focal)).save(out/(name+'.png'))
        finally:r.release()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);render(p.parse_args().out)
