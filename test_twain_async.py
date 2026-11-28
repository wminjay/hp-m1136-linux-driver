"""Real concurrent worker/snapshot/cancel/close tests, never scanner access."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=('positive','palette','stale','foreign','reentry','early-close','disable','reset','end-active','error','dirty','post-fail','release-fail','event-fail','thread-fail','start-close-fail','wait-fail','thread-close-fail','event-close-fail','signal-fail','timeout','wake-before-exit')
CASES+=('module-get-fail','module-get-dirty','module-get-empty','module-free-fail','module-start-free-fail','palette-quarantine','capture-quarantine','repeat')
CASES+=('capture-start-quarantine','palette-start-quarantine')
CASES+=('ui-preview','ui-final','ui-preview-final','ui-cancel','ui-wake-before-exit','ui-close-active','ui-view-uncertain')
class Async(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-async-') as td:
            n=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';stems=('twain_core','twain_scan_settings','twain_dib','twain_file','twain_async_win32')
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DSW_TEST_API','-pthread','-I'+str(n),*flags,*[str(n/(s+'.c')) for s in stems],str(ROOT/'test_twain_async.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'));self.assertEqual(r.stdout,(case+' async capture passed; real pthread, synthetic provider\n').encode());self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
