"""Unchanged split corners must retain the authored XYZ precision."""
from collections import Counter
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import numpy as np
from tests.test_room3d_globe_precision import HARDWARE,mesh,parse
from room3d_projection import assign


class ProjectionPrecisionTests(unittest.TestCase):
    def split(self,lines,transform=None):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'fixture.obj';p.write_text('\n'.join(lines)+'\n')
            p.with_suffix('.cameras').write_text('nopaint metal\n')
            with patch('room3d_projection.art_cameras',return_value=[]):
                if transform is None:return assign(p,Path('unused.RDT'))[0]
                with patch('room3d_projection.assign_polygon',side_effect=transform):
                    return assign(p,Path('unused.RDT'))[0]

    def test_actual_precise_hardware_survives_the_split_path(self):
        for centre,radius,stretch,rings in HARDWARE:
            with self.subTest(centre=centre):
                models=[]
                for dy in [0,6800]:
                    m=mesh();m.phase=(0,-dy,0);m.sphere((centre[0],centre[1]+dy,centre[2]),radius,'metal',rings=rings,segments=48,stretch=stretch,precision=3)
                    before,_,_=parse(m.lines);after,uv,faces=parse(self.split(m.lines))
                    np.testing.assert_array_equal(before[:,:3],after[:,:3])
                    after[:,1]=np.round(after[:,1]-dy,3);models.append(after)
                    points=after[:,:3].astype(np.float32).astype(float);edges=Counter()
                    for f in faces:
                        ps=[tuple(points[i])for i in f]
                        self.assertEqual(len(ps),len(set(ps)))
                        area=sum((np.cross(points[f[i]]-points[f[0]],points[f[i+1]]-points[f[0]])for i in range(1,len(f)-1)),np.zeros(3))
                        self.assertGreater(np.linalg.norm(area),1e-8)
                        for a,b in zip(ps,ps[1:]+ps[:1]):edges[tuple(sorted((a,b)))]+=1
                    self.assertTrue(all(n==2 for n in edges.values()))
                    self.assertTrue(np.isfinite(uv).all())
                np.testing.assert_array_equal(models[0],models[1])

    def test_integer_corners_keep_the_previous_coordinate_output(self):
        lines=['usemtl metal','v 30000 -8598 12270 0.5 0.6 0.7',
               'v 30001 -8598 12270 0.5 0.6 0.7','v 30000 -8599 12270 0.5 0.6 0.7','f 1 2 3']
        records=self.split(lines)
        self.assertEqual([l for l in records if l.startswith('v ')],
                         ['v 30000 -8598 12270 0.5000 0.6000 0.7000',
                          'v 30001 -8598 12270 0.5000 0.6000 0.7000',
                          'v 30000 -8599 12270 0.5000 0.6000 0.7000'])

    def test_newly_interpolated_vertices_keep_the_existing_formatter(self):
        lines=['usemtl metal','v 1772.123 -8598.005 12270.789 0.5 0.6 0.7',
               'v 1773.234 -8597.994 12271.801 0.5 0.6 0.7','v 1774.345 -8596.983 12272.813 0.5 0.6 0.7','f 1 2 3']
        mid=[]
        def interpolate(poly,*args):
            p=(poly[0]+poly[1])/2;mid.append(p);return [(np.array([poly[0],p,poly[2]]),-1)]
        records=self.split(lines,interpolate)
        self.assertIn('v 1772.123 -8598.005 12270.789 0.5000 0.6000 0.7000',records)
        expected='v %.6g %.6g %.6g %.4f %.4f %.4f'%tuple(mid[0][:6]);self.assertIn(expected,records)


if __name__=='__main__':unittest.main()
