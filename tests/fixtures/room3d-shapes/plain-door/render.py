"""Asset-free 854x480 comparison of a plain casing and the default head cap."""
from pathlib import Path
import argparse, sys, tempfile
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / 'tools'))
from room3d_handmade import Mesh
from room3d_reading import Builder
from room3d_render import Draw, Scene, Renderer, read_obj, SOURCE_PROCEDURAL


def render(out):
    out.mkdir(parents=True, exist_ok=True)
    light = np.array([.35, -.5, .8]); light /= np.linalg.norm(light)
    def shade(point, normal):
        return (.25 + .75 * abs(float(np.dot(normal, light))),) * 3
    for case, cap, width, head in [('cap',True,120,None), ('plain',False,120,None), ('wide',False,300,110)]:
        mesh = Mesh('fixture', {'doorart.0': {}, 'wood': {}}, shade)
        mesh.lines.append('# obj door.0 door'); mesh.set_group('door_0')
        builder = Builder.__new__(Builder); builder.mesh = mesh
        builder._real_door('south', 0, -700, 700, 1500, -1500,
                           'doorart.0', 'wood', width=width, panels=[], thickness=80,
                           cap=cap, head_height=head)
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / 'fixture.obj'; p.write_text('\n'.join(mesh.lines) + '\n')
            parsed = read_obj(p); n = len(parsed.positions)
            rgba = np.concatenate([parsed.colors, np.ones((n, 3, 1))], axis=-1)
            draw = Draw('white', True, True, False, 0, parsed.positions, parsed.uvs, rgba,
                        SOURCE_PROCEDURAL, parsed.label, parsed.shell, materials=np.zeros(n))
            points = parsed.positions.reshape(-1, 3)
            scene = Scene('fixture', parsed, [draw], {'white': np.full((2, 2, 3), 255)},
                          {}, (points.min(0), points.max(0)))
            renderer = Renderer(scene)
            try:
                for name, eye in [('front', [0, 0, 5200]), ('side', [2600, 200, 5000])]:
                    Image.fromarray(renderer.render(eye, [0, 0, 0])).save(
                        out / f'{case}-{name}.png')
            finally:
                renderer.release()


if __name__ == '__main__':
    p = argparse.ArgumentParser(); p.add_argument('--out', type=Path, required=True)
    render(p.parse_args().out)
