"""Retained-mode acceptance, callback guards and uncertain ownership."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=('normal','reset','empty','complete-fail','count-fail','take-fail','dirty-fail','release-fail','clear-fail')
class PreviewCore(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-preview-core-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),
                *[str(native/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_publication')],
                str(ROOT/'test_twain_preview_core.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stdout);self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
