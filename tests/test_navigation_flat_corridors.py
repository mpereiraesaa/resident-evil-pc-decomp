"""Full flat floors fit the bounded profile without dropping floor checks."""
import sys,tempfile,unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'tools'))
from adapt_stair_navigation import adapt


class FlatCorridorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.mesh=self.root/'floor.obj';self.hint=self.root/'route.stairs';self.out=self.root/'out.stairs'

    def floor(self,regions):
        lines=['g floor'];n=0
        for x0,x1,y in regions:
            lines += [f'v {x0} {y} 0',f'v {x1} {y} 0',f'v {x1} {y} 4000',f'v {x0} {y} 4000',f'f {n+1} {n+2} {n+3} {n+4}'];n+=4
        self.mesh.write_text('\n'.join(lines)+'\n')

    def test_long_flat_floor_keeps_full_endpoints_width_and_dense_support(self):
        self.floor([(0,57000,0)])
        self.hint.write_text('RE1STAIRS 1\nramp 1000 0 2000 56000 0 2000 600\n')
        report=adapt(self.mesh,self.hint,self.out)
        ramps=[l for l in self.out.read_text().splitlines() if l.startswith('ramp ')]
        self.assertEqual(len(ramps),1)
        self.assertEqual(list(map(float,ramps[0].split()[1:])),[1000,0,2000,56000,0,2000,600])
        self.assertGreater(report['samples'],800);self.assertEqual(report['unsupported'],0)
        self.assertEqual(report['maximum_nearest_error'],0)

    def test_interior_gap_is_rejected_before_coalescing(self):
        self.floor([(0,27000,0),(28000,57000,0)])
        self.hint.write_text('RE1STAIRS 1\nramp 1000 0 2000 56000 0 2000 600\n')
        with self.assertRaisesRegex(ValueError,'Internal floor gap'):
            adapt(self.mesh,self.hint,self.out)
        self.assertFalse(self.out.exists())

    def test_real_floor_height_changes_retain_their_profile_pieces(self):
        self.floor([(0,3000,0),(3000,6000,-300)])
        self.hint.write_text('RE1STAIRS 1\nramp 1000 0 2000 5000 0 2000 600\n')
        report=adapt(self.mesh,self.hint,self.out)
        ramps=[list(map(float,l.split()[1:])) for l in self.out.read_text().splitlines() if l.startswith('ramp ')]
        self.assertGreater(len(ramps),1)
        self.assertEqual((ramps[0][1],ramps[-1][4]),(0,-300))
        self.assertTrue(any(a[1]!=a[4] for a in ramps));self.assertTrue(report['passed'])


if __name__=='__main__':unittest.main()
