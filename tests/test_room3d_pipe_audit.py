"""Horizontal handles are judged by their radial section, not an XZ slice."""
import tempfile,unittest
from pathlib import Path
from tests.test_room3d_quality_tools import build
from room3d_audit import audit


class PipeAuditTests(unittest.TestCase):
    def result(self,end,segments,radius=30,caps=True,via=None):
        body=f'[[object]]\nkind="pipe"\nfrom=[4000,-1500,5000]\nto={end}\nradius={radius}\nsegments={segments}\ncaps={str(caps).lower()}\n'
        if via:body+='via='+str(via)+'\n'
        _,m=build(body)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'pipe.obj';p.write_text('\n'.join(m.lines))
            return audit(p)['object.0']['failures']

    def test_smooth_pipes_pass_along_each_axis_and_a_tilt(self):
        for end in [[4300,-1500,5000],[4000,-1800,5000],[4000,-1500,5300],[4230,-1440,5080]]:
            with self.subTest(end=end):self.assertNotIn('primitive',self.result(end,24))

    def test_coarse_sections_still_fail_in_every_orientation(self):
        for segments in [4,8]:
            for end in [[4300,-1500,5000],[4000,-1800,5000],[4000,-1500,5300],[4230,-1440,5080]]:
                with self.subTest(segments=segments,end=end):self.assertIn('primitive',self.result(end,segments))

    def test_wide_short_pipe_uses_its_cap_axis(self):
        self.assertNotIn('primitive',self.result([4000,-1500,5040],24,radius=100))

    def test_bending_does_not_hide_a_coarse_section_or_an_open_end(self):
        self.assertIn('primitive',self.result([4400,-1700,5200],8,via=[[4200,-1500,5000]]))
        self.assertIn('open-edges',self.result([4300,-1500,5000],24,caps=False))


if __name__=='__main__':unittest.main()
