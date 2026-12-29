"""Asset-free native baseboard/dentil junctions through the actual builder."""
from pathlib import Path
from unittest.mock import patch
import argparse,sys,tempfile
import numpy as np
from PIL import Image
ROOT=Path(__file__).resolve().parents[4];sys.path.insert(0,str(ROOT/'tools'))
from room3d_reading import Builder
from room3d_door_frame import emit_profiled_frame
from room3d_render import Draw,Scene,Renderer,read_obj,SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True,exist_ok=True)
    for feature in ['baseboard','dentils']:
        for state,enabled in [('before',False),('after',True)]:
            shell=dict(floor=0,ceiling=-1500,auto_ceiling=False,skirting=180 if feature=='baseboard'else 0,cornice=0)
            if feature=='dentils':shell['dentils']=dict(width=100,gap=10,height=90,depth=80,bottom=30)
            spec=dict(room='fixture',seed=1,shell=shell,lighting=dict(ambient=[1,1,1]),
                zone=[dict(box=[-800,0,800,1500],open_ceiling=True,open_sides=['north','west','east'])],
                door=[dict(wall='south',line=0,span=[-350,350],top=-1100,bottom=0,frame_width=160,frame_cuts_skirting=enabled)])
            with patch('room3d_reading.survey',return_value=dict(cameras=[],boundaries=[])):
                b=Builder(spec,Path('no-assets.RDT'))
            b.shell();material=b.use('wood.frame');b.mesh.set_group('door_0')
            emit_profiled_frame(b.mesh,'south',0,-350,350,0,-1100,160,110,10,
                [[0,.8],[.1,1],[.3,.4],[.7,.65],[1,.25]],material,material)
            with tempfile.TemporaryDirectory()as tmp:
                path=Path(tmp)/'fixture.obj';path.write_text('\n'.join(b.mesh.lines)+'\n');obj=read_obj(path)
                materials=sorted(set(obj.material));draws=[]
                # Flat diagnostic colours expose the overlap; never game paint.
                colors={'wood':[45,115,180],'wood.frame':[190,125,65],'plaster':[115,115,115],'parquet':[80,80,90]}
                textures={m:np.array([[colors.get(m,[100,100,100])]],dtype='uint8')for m in materials}
                for i,m in enumerate(materials):
                    mask=np.asarray(obj.material)==m;n=int(mask.sum());rgba=np.concatenate([obj.colors[mask],np.ones((n,3,1))],axis=-1)
                    draws.append(Draw(m,True,True,False,0,obj.positions[mask],obj.uvs[mask],rgba,
                        SOURCE_PROCEDURAL,obj.label[mask],obj.shell[mask],materials=np.full(n,i)))
                points=obj.positions.reshape(-1,3);scene=Scene('fixture',obj,draws,textures,{},(points.min(0),points.max(0)))
                renderer=Renderer(scene)
                try:
                    for view,eye,target,focal in [('front',[0,-600,1800],[0,-600,10],180),('foot',[-600,-260,550],[-430,-30,8],220)]:
                        Image.fromarray(renderer.render(eye,target,focal)).save(out/f'{feature}-{state}-{view}.png')
                finally:renderer.release()


if __name__=='__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    render(parser.parse_args().out)
