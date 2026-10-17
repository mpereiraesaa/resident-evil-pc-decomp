"""Shared-storey stairs and voids must keep their actual geometry."""

import tempfile
import unittest
from pathlib import Path

from tests.test_room3d_quality_tools import ASSETS, Builder, build, load_reading


def vertices(mesh):
    return [tuple(map(float, line.split()[1:4])) for line in mesh.lines if line.startswith('v ')]


class StoreyShellTests(unittest.TestCase):
    def test_only_a_real_lower_ceiling_gets_a_boundary_soffit(self):
        for is_open in (True, False):
            original, _ = build('[[zone]]\nbox=[7074,2250,10000,8136]\nceiling=-2000\n'
                               f'open_ceiling={str(is_open).lower()}\n')
            reading = original.reading
            reading['shell'].update(auto_ceiling=False, cornice=0, skirting=0)
            reading['zone'][0]['ceiling'] = -4200
            reading['zone'][1]['ceiling'] = -2000
            builder = Builder(reading, ASSETS/'Stage4/ROOM4020.RDT')
            builder.shell()
            mesh = builder.mesh
            # The shared X=7074 boundary is internal: any vertical face
            # there is a soffit, away from the shell and outer enclosure.
            vs = []
            boundary = []
            for line in mesh.lines:
                if line.startswith('v '):
                    vs.append(tuple(map(float,line.split()[1:4])))
                elif line.startswith('f '):
                    points=[vs[int(ref.split('/')[0])-1] for ref in line.split()[1:]]
                    if (all(p[0] == 7074 for p in points)
                            and min(p[1] for p in points) < -2000
                            and max(p[1] for p in points) > -4200):
                        boundary.append(points)
            self.assertEqual(bool(boundary), not is_open)

    def test_explicit_stair_fill_translates_with_its_treads(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/'ROOM4020.toml').write_text(
                'room="ROOM4020"\nseed=1\n[shell]\nfloor=0\nceiling=-30000\n'
                'auto_ceiling=false\n[[zone]]\nbox=[1764,2250,7074,8136]\n'
                '[[stair]]\nx=[3000,5000]\nz=[4000,6000]\ndirection="east"\n'
                'base=0\ntop=-1000\nsteps=4\nfill=0\ntread_material="wood"\n')
            (root/'ROOM4021.toml').write_text(
                'room="ROOM4021"\nbase={reading="ROOM4020",y=6800}\n')
            inherited=load_reading(root/'ROOM4021.toml')
            self.assertEqual(inherited['stair'][0]['fill'],6800)
            models=[]
            for room,dy in [('ROOM4020',0),('ROOM4021',6800)]:
                builder=Builder(load_reading(root/f'{room}.toml'),ASSETS/'Stage4/ROOM4020.RDT')
                builder.stairs()
                models.append([(x,y-dy,z) for x,y,z in vertices(builder.mesh)])
            self.assertTrue(models[0])
            self.assertEqual(models[0],models[1])


if __name__ == '__main__':
    unittest.main()
