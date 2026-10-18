"""Asset-free native comparison of default tiles and retained photo highlights."""
from pathlib import Path
from types import SimpleNamespace
import argparse,sys,tempfile
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'tools'))
from room3d_handmade import Mesh
from room3d_render import build_patch_texture,read_obj,Draw,Scene,Renderer,SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True,exist_ok=True)
    yy,xx=np.mgrid[:128,:128]
    light=.3+.7*np.exp(-((xx-44)**2/12+(yy-46)**2/35))
    source=light[...,None]*np.array([245,220,130])
    camera=dict(index=0,origin=[0,0,0],target=[0,0,1000],roll=0,fov=220)
    patch=SimpleNamespace(origin=np.array([-300,-300,1000]),a=np.array([300,-300,1000]),b=np.array([-300,300,1000]))
    for name,keep in [('default',False),('retained',True)]:
        tile,_=build_patch_texture(patch,camera,source,flatten_light=not keep)
        spec=dict(tile=(260,260),static_light=1,sampler='linear_wrap')
        if keep:spec['leaf']=((0,-30,100),(1,0,0),(0,1,0),260,260)
        def shade(p,n):return (.4+.6*max(0,n[2]),)*3
        mesh=Mesh('fixture',{'metal':spec},shade)
        mesh.sphere((0,0,0),72,'metal',rings=24,segments=48,stretch=(1,1.67,.15),precision=3)
        mesh.tube((0,0,0),(0,0,80),28,'metal',segments=24)
        mesh.sphere((0,0,100),65,'metal',rings=32,segments=48,precision=3)
        with tempfile.TemporaryDirectory()as tmp:
            p=Path(tmp)/'fixture.obj';p.write_text('\n'.join(mesh.lines)+'\n');obj=read_obj(p);n=len(obj.positions)
            colors=np.concatenate([obj.colors,np.ones((n,3,1))],axis=-1)
            draw=Draw('metal',True,True,False,0,obj.positions,obj.uvs,colors,SOURCE_PROCEDURAL,obj.label,obj.shell,materials=np.zeros(n))
            points=obj.positions.reshape(-1,3)
            scene=Scene('fixture',obj,[draw],{'metal':np.clip(tile,0,255).astype('uint8')},{},(points.min(0),points.max(0)))
            r=Renderer(scene)
            try:
                for view,eye in [('front',[0,0,650]),('side',[300,40,550])]:
                    Image.fromarray(r.render(eye,[0,0,80],220)).save(out/f'{name}-{view}.png')
            finally:r.release()


if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--out',type=Path,required=True);render(p.parse_args().out)
