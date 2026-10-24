"""Compile/run actual 32-bit QA state transitions without a renderer."""
from pathlib import Path
import subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parents[1]
class CapturePoseTest(unittest.TestCase):
    def test_hold_pose_until_backend_consumes_named_frame(self):
        with tempfile.TemporaryDirectory(prefix='re1-qa-pose-') as directory:
            exe=Path(directory)/'test'
            subprocess.run(['g++','-m32','-std=c++17','-O2','-ffunction-sections','-fdata-sections',str(ROOT/'tests/qa_capture_pose_test.cpp'),'-Wl,--gc-sections','-o',str(exe)],check=True,capture_output=True,text=True)
            subprocess.run([str(exe)],check=True)
if __name__=='__main__': unittest.main()
