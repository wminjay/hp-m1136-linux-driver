"""Application-side image filter COM routes, with injected synthetic services."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parent
CASES=('normal','factory','init-category-1','init-category-2','init-category-3','callback','apply',
       'preview','preview-raw','preview-invalid','preview-category','preview-limits','preview-cancel','preview-skip','proxy','cancel','terminal-resume',
       'reset-cancel','processing-fail','callback-fail','processing-block','unfinished','allocate-fail',
       'find-fail','find-dirty','cache-fail','cache-dirty','read-block','stop-false','stop-more','next-dirty',
       'bypass-1','bypass-2','bypass-3','deallocate-fail','replace','replace-invalid',
       *('read-fail-'+str(i) for i in range(1,11)),*('preview-read-fail-'+str(i) for i in range(1,18)))

def verify(binary,case):
    r=subprocess.run([str(binary),case],capture_output=True,timeout=15)
    if r.returncode or r.stderr or r.stdout!=(case+' image filter COM passed; synthetic services only\n').encode():
        raise AssertionError(f'{case}: wait={r.returncode}, stdout={r.stdout!r}, stderr={r.stderr!r}')

class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-filter-com-') as name:
            native=ROOT/'driver_reimplementation/native';binary=Path(name)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DIMF_TEST_API','-I'+str(native),*flags,
                  str(native/'image_filter_com.c'),str(ROOT/'test_image_filter_com.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):verify(binary,case)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def integration(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-filter-integration-') as name:
            native=ROOT/'driver_reimplementation/native';binary=Path(name)/'fixture'
            sources=[native/n for n in ('image_filter.c','image_filter_win32.c','image_filter_com.c')]
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DIMF_TEST_API','-ffp-contract=off','-I'+str(native),*flags,
                  *map(str,sources),str(ROOT/'test_image_filter_integration.c'),'-lm','-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());verify(binary,'engine')
    def test_engine_integration(self):self.integration(['-O2'])
    def test_engine_integration_sanitizers(self):self.integration(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])

if __name__=='__main__':unittest.main()
