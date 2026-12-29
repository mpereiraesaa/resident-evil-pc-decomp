"""Small 32-bit fake-clock tests for actual Profile.cpp tick aggregation."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class ProfileTickTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        if not shutil.which('g++'):raise unittest.SkipTest('g++ unavailable')
        cls.temp=tempfile.TemporaryDirectory(prefix='re1-profile-tick-');cls.exe=Path(cls.temp.name)/'tick'
        subprocess.run(['g++','-m32','-std=c++17','-O1','-ffunction-sections','-fdata-sections',str(ROOT/'tests/profile_tick_test.cpp'),'-Wl,--gc-sections','-o',str(cls.exe)],cwd=ROOT,check=True,capture_output=True,text=True)
    @classmethod
    def tearDownClass(cls):cls.temp.cleanup()
    def run_case(self,mode):subprocess.run([str(self.exe),str(mode)],check=True)
    def test_disabled_has_no_clock_format_or_allocation(self):self.run_case(0)
    def test_exact_wall_segments_context_and_capture_buckets(self):self.run_case(1)
    def test_early_completion_duplicate_and_missing_boundaries(self):self.run_case(2)
    def test_invalid_clock_values_and_negative_epoch(self):self.run_case(3)
    def test_bounded_context_capacity_period_flush_and_saturation(self):self.run_case(4)
    def test_explicit_flush_reports_only_completed_samples_and_keeps_session_max(self):self.run_case(5)
    def test_profile_clock_routes_platform_time_and_rejects_invalid_presentation_samples(self):self.run_case(6)
if __name__=='__main__':unittest.main()
