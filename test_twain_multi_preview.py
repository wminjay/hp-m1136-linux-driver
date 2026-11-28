"""Actual bound batch reception, page selection, editing and lifetime."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from test_capture_win32 import STEMS
ROOT=Path(__file__).resolve().parent
CASES=tuple((case,str(pixel)) for pixel in range(4) for case in ('normal','accept','view-alloc','limit','free-fail','empty'))
CASES += (('order','2'),('navigate','2'))
class MultiPreview(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-multi-preview-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',
                '-DSW_TEST_API','-pthread',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],
                str(ROOT/'test_twain_multi_preview.c'),'-o',str(binary)],capture_output=True,timeout=90)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),*case],capture_output=True,timeout=45)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertIn(b'PASS ',r.stdout)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
