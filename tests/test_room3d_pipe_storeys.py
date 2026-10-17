"""A shared-storey fixture must carry every bend with its body and lights."""

import tempfile
import unittest
from pathlib import Path

from tests.test_room3d_quality_tools import ASSETS, Builder, load_reading


class PipeStoreyTests(unittest.TestCase):
    def test_endpoints_and_bends_build_one_translated_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'ROOM4020.toml').write_text(
                'room = "ROOM4020"\nseed = 1\n'
                '[shell]\nfloor = 0\nceiling = -30000\nauto_ceiling = false\n'
                '[[zone]]\nbox = [1764,2250,7074,8136]\n'
                '[[object]]\nkind = "pipe"\nfrom = [4000,-8000,5000]\n'
                'via = [[4200,-6000,5000],[4500,-5500,5200]]\n'
                'to = [4700,-5000,5400]\nradius = 25\nmaterial = "iron"\n'
                '[[object]]\nkind = "pipe"\nfrom = [4000,-9000,5000]\n'
                'to = [4000,-8000,5000]\nmaterial = "iron"\n'
                '[[object]]\nkind = "rail"\nfrom = [5000,6000]\n'
                'to = [6000,6000]\ny = -1000\nmaterial = "wood"\n')
            (root / 'ROOM4021.toml').write_text(
                'room = "ROOM4021"\nbase = {reading="ROOM4020",y=6800}\n')
            inherited = load_reading(root / 'ROOM4021.toml')
            pipe, straight, rail = inherited['object']
            self.assertEqual(pipe['from'], [4000,-1200,5000])
            self.assertEqual(pipe['via'], [[4200,800,5000],[4500,1300,5200]])
            self.assertEqual(pipe['to'], [4700,1800,5400])
            self.assertNotIn('via', straight)
            self.assertEqual(rail['from'], [5000,6000])
            self.assertEqual(rail['to'], [6000,6000])
            self.assertEqual(rail['y'], 5800)
            fixtures = []
            for name, dy in [('ROOM4020',0),('ROOM4021',6800)]:
                builder = Builder(load_reading(root / f'{name}.toml'), ASSETS/'Stage4/ROOM4020.RDT')
                vertices, current, fixture = [], None, []
                for line in builder.build().lines:
                    if line.startswith('# obj '):
                        current = line.split()[2]
                    elif line.startswith('v '):
                        x,y,z = map(float, line.split()[1:4])
                        vertices.append((round(x,2),round(y-dy,2),round(z,2)))
                    elif line.startswith('f ') and current in ('object.0','object.1','object.2'):
                        fixture.append(tuple(vertices[int(ref.split('/')[0])-1] for ref in line.split()[1:]))
                fixtures.append(fixture)
            self.assertTrue(fixtures[0])
            self.assertEqual(fixtures[0], fixtures[1])


if __name__ == '__main__':
    unittest.main()
