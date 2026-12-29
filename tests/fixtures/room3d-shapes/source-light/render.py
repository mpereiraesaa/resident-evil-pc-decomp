"""Asset-free native views of reconstructed grain with source shadow restored."""
from pathlib import Path
import argparse, sys, tempfile
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_handmade import Mesh
from room3d_reading import Builder
from room3d_door_art import preserve_source_light
from room3d_render import Draw, Scene, Renderer, read_obj, SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True, exist_ok=True)
    yy, xx = np.mgrid[:512, :512]
    grain = 100 + 6 * (xx % 8 < 3) + 10 * (yy % 32 < 2)
    repaired = grain[..., None] * np.array([1.1, 1., .85])
    source = repaired * np.linspace(1, .1, 512)[:, None, None]
    restored = preserve_source_light(repaired, source, np.ones((512,512), bool), [32, .25, 1.5])
    mesh = Mesh('fixture', {'doorart.0': {'leaf': ((700,1500,-160),(-1,0,0),(0,-1,0),1400,3000)},
                            'wood': {}}, lambda *_: (1,1,1))
    mesh.set_group('door_0')
    builder = Builder.__new__(Builder); builder.mesh = mesh
    builder._real_door('south', 0, -700, 700, 1500, -1500,
                       'doorart.0', 'wood', width=90, panels=[], thickness=80, cap=False)
    with tempfile.TemporaryDirectory() as tmp:
        obj=Path(tmp)/'fixture.obj';obj.write_text('\n'.join(mesh.lines)+'\n');parsed=read_obj(obj)
        materials=sorted(set(parsed.material)); points=parsed.positions.reshape(-1,3)
        rgba=np.concatenate([parsed.colors,np.ones((*parsed.colors.shape[:2],1))],axis=-1)
        for name,pixels in [('repaired',repaired),('restored',restored)]:
            textures={'doorart.0':np.clip(pixels,0,255).astype('uint8'),'wood':np.full((2,2,3),50,dtype='uint8')}
            draws=[]
            for index,mat in enumerate(materials):
                keep=np.array(parsed.material)==mat
                draws.append(Draw(mat,True,True,False,0,parsed.positions[keep],parsed.uvs[keep],rgba[keep],
                    SOURCE_PROCEDURAL,parsed.label[keep],parsed.shell[keep],materials=np.full(keep.sum(),index)))
            scene=Scene('fixture',parsed,draws,textures,{},(points.min(0),points.max(0)))
            renderer=Renderer(scene)
            try:
                Image.fromarray(renderer.render([0,0,5200],[0,0,0])).save(out/f'{name}-front.png')
                Image.fromarray(renderer.render([2000,200,4200],[0,0,0])).save(out/f'{name}-side.png')
            finally: renderer.release()


if __name__ == '__main__':
    parser=argparse.ArgumentParser();parser.add_argument('--out',type=Path,required=True)
    render(parser.parse_args().out)
