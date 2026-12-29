"""Asset-free native views of closed, mitered profiled door trim."""
from pathlib import Path
import argparse
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_handmade import Mesh
from room3d_door_frame import emit_profiled_frame
from room3d_render import Draw, Scene, Renderer, read_obj, SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True, exist_ok=True)
    yy, xx = np.mgrid[:64, :64]
    # Synthetic directional grain is a diagnostic, never original-art paint.
    grain = 0.75 + 0.25*np.sin(xx*.7)*np.sin(yy*.11)
    textures = {'jamb': (grain[..., None]*np.array([150,105,58])).astype('uint8'),
                'head': (grain.T[..., None]*np.array([150,105,58])).astype('uint8')}
    mats = {name: dict(tile=(240,240), static_light=1, sampler='linear_wrap')
            for name in textures}
    m = Mesh('fixture', mats, lambda p,n:(.35+.65*max(0,n[2]),)*3)
    emit_profiled_frame(m,'south',0,-450,450,600,-600,120,120,40,
        [[0,.35],[.12,.4],[.24,1],[.43,.9],[.58,.5],[.78,.55],[1,.25]],'jamb','head')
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
            views=[('front',[0,-50,1800],[0,-50,0],220),
                   ('back',[0,-50,-1800],[0,-50,0],220),
                   ('miter-side',[1100,-550,650],[450,-600,0],220),
                   ('foot-below',[850,1100,600],[500,500,0],220)]
            for name,eye,target,focal in views:
                Image.fromarray(r.render(eye,target,focal)).save(out/(name+'.png'))
        finally:r.release()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);render(p.parse_args().out)
