"""Bound window events retain/refresh the ratio against original focus results."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
from test_capture_win32 import STEMS
ROOT=Path(__file__).resolve().parent
MESSAGE=b'connected Size ratio retains scale-only state and refreshes on constraint enable; synthetic only\n'
class RatioWindow(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-ratio-window-') as folder:
            native=ROOT/'driver_reimplementation/native';binary=Path(folder)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-DSW_TEST_API',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_size_ratio_window.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,MESSAGE,b''))
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
