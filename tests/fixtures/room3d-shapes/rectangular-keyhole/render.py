"""Asset-free native views of a rectangular plate with a real lock opening."""
from pathlib import Path
import argparse
import sys
import tempfile

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_handmade import Mesh
from room3d_keyhole import emit_keyhole_plate
from room3d_render import Draw, Scene, Renderer, read_obj, SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True, exist_ok=True)
    yy, xx = np.mgrid[:64, :64]
    glint = .25 + .75*np.exp(-((yy-15)/9)**2)
    textures = {'metal': (glint[..., None]*np.array([220,170,80])).astype('uint8'),
                'well': np.broadcast_to(np.array([24,28,32], 'uint8'), (4,4,3))}
    for well, views in [(False, [('open-front',[0,0,600]),('open-back',[0,0,-600])]),
                        (True, [('well-side',[200,30,500]),('well-below',[-100,230,500])])]:
        mat = dict(tile=(210,572), static_light=1, sampler='linear_wrap',
                   leaf=((-52.5,-143,0),(1,0,0),(0,1,0),210,572))
        mesh = Mesh('fixture', {'metal':mat,'well':{}},
                    lambda p,n:(.4+.6*abs(n[2]),)*3)
        spec = dict(at=[0,0], y=0, outline='rectangle', radii=[52.5,143],
                    thickness=6, hole_radius=12, hole_y=-54,
                    stem_half_width=5, stem_bottom=-4)
        if well:
            spec.update(well_material='well',well_depth=5,well_thickness=.5)
        emit_keyhole_plate(mesh,spec,'metal','well' if well else None)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'fixture.obj';path.write_text('\n'.join(mesh.lines)+'\n')
            obj=read_obj(path);draws=[];materials=sorted(set(obj.material))
            for i,material in enumerate(materials):
                mask=np.asarray(obj.material)==material;n=int(mask.sum())
                rgba=np.concatenate([obj.colors[mask],np.ones((n,3,1))],axis=-1)
                draws.append(Draw(material,True,True,False,0,obj.positions[mask],obj.uvs[mask],rgba,
                                  SOURCE_PROCEDURAL,obj.label[mask],obj.shell[mask],materials=np.full(n,i)))
            points=obj.positions.reshape(-1,3)
            scene=Scene('fixture',obj,draws,textures,{},(points.min(0),points.max(0)))
            renderer=Renderer(scene)
            try:
                for name,eye in views:
                    Image.fromarray(renderer.render(eye,[0,0,0],220)).save(out/(name+'.png'))
            finally:
                renderer.release()


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--out',type=Path,required=True)
    render(parser.parse_args().out)
