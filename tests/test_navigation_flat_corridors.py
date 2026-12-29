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

    def test_same_model_seam_keeps_its_translation_and_requires_new_runtime(self):
        self.floor([(0,6000,0)])
        self.hint.write_text('RE1STAIRS 1\nramp 1000 0 2000 5000 0 2000 600\nportal 4 4500 0 2000 300\nseam 4 6800\n')
        adapt(self.mesh,self.hint,self.out)
        self.assertTrue(self.out.read_text().startswith('RE1STAIRS 4\n'))
        self.assertIn('seam 4 6800\n',self.out.read_text())
        self.assertNotIn('arrival ',self.out.read_text())

    def test_invalid_or_ambiguous_seam_never_writes_a_profile(self):
        self.floor([(0,6000,0)])
        base='RE1STAIRS 1\nramp 1000 0 2000 5000 0 2000 600\nportal 4 4500 0 2000 300\n'
        for bad in ['seam 4 nan','seam 4 65536','seam -1 0','seam 4 1 2','seam 4 1\nseam 4 2','seam 3 6800','seam 4 6800\narrival 4 4500 0 2000 0']:
            with self.subTest(bad=bad):
                self.hint.write_text(base+bad+'\n')
                with self.assertRaisesRegex(ValueError,'[Ss]eam'):
                    adapt(self.mesh,self.hint,self.out)
                self.assertFalse(self.out.exists())


if __name__=='__main__':unittest.main()
