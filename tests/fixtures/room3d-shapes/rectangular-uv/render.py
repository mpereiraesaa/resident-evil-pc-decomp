"""Asset-free native views of square versus independent static UV periods."""
from pathlib import Path
from unittest.mock import patch
import argparse
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT=Path(__file__).resolve().parents[4]
sys.path.insert(0,str(ROOT/'tools'))
from room3d_reading import Builder
from room3d_handmade import Mesh
from room3d_render import Draw,Scene,Renderer,read_obj,SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True,exist_ok=True)
    # Diagnostic source: one half-tile represents a180x1200 strip. Its12
    # rows are100 world units each; two columns are90 world units each.
    yy,xx=np.mgrid[:128,:128]
    checker=((xx//64+yy//11)%2)[...,None]
    half=np.where(checker,np.array([150,110,60]),np.array([65,100,135])).astype('uint8')
    half[(xx%64<2)|(yy%11<2)]=[220,220,215]
    tile=np.concatenate([half,half[:,::-1]],axis=1)
    tile=np.concatenate([tile,tile[::-1]],axis=0)
    for name,period in [('square',None),('rectangular',[360,2400])]:
        exemplar=dict(material='wood.strip',camera=0,at=[0,0,0],side=180,
                      uv_origin=[-90,-1200,20],uv_axes='xy')
        if period is not None:exemplar['uv_period']=period
        reading=dict(room='fixture',seed=1,static_paint=True,shell=dict(floor=0,auto_ceiling=False),
                     zone=[],exemplar=[exemplar])
        with patch('room3d_reading.survey',return_value=dict(cameras=[],boundaries=[])):
            builder=Builder(reading,Path('no-assets.RDT'))
        builder.palette.use('wood.strip');spec=builder.palette.spec['wood.strip']
        mesh=Mesh('fixture',{'wood.strip':spec},lambda p,n:(.65+.35*max(0,n[2]),)*3)
        mesh.box((-90,-1200,-20),(90,0,20),'wood.strip')
        with tempfile.TemporaryDirectory()as tmp:
            path=Path(tmp)/'fixture.obj';path.write_text('\n'.join(mesh.lines)+'\n');obj=read_obj(path);n=len(obj.positions)
            rgba=np.concatenate([obj.colors,np.ones((n,3,1))],axis=-1)
            draw=Draw('wood.strip',True,True,False,0,obj.positions,obj.uvs,rgba,
                      SOURCE_PROCEDURAL,obj.label,obj.shell,materials=np.zeros(n))
            points=obj.positions.reshape(-1,3)
            scene=Scene('fixture',obj,[draw],{'wood.strip':tile},{},(points.min(0),points.max(0)))
            renderer=Renderer(scene)
            try:
                for view,eye in [('front',[0,-600,1800]),('side',[550,-450,1500])]:
                    Image.fromarray(renderer.render(eye,[0,-600,0],180)).save(out/f'{name}-{view}.png')
            finally:renderer.release()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    render(parser.parse_args().out)
