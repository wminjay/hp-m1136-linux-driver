"""Native modeless progress, counted window reference and indicator contracts."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=('positive','hidden','reuse','external-destroy','common-fail','create-fail','create-dirty','create-mismatch','create-no-init','module-fail','module-dirty','module-empty','module-free-fail','start-free-fail','destroy-fail','destroy-no-nc','wrong-thread','cancel-click','cancel-key','cancel-hidden','cancel-fail','cancel-repeat','event-consume','event-parent-timer','pump-translate','pump-dialog','pump-budget','large-progress','indicators','cleanup-order','cleanup-fail','worker-post','packed-progress')
CASES+=('cleanup-reentry','memory-reentry')
class Progress(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-progress-') as td:
            n=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';stems=('twain_core','twain_scan_settings','twain_dib','twain_file','twain_progress_win32')
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DSW_TEST_API','-pthread','-I'+str(n),*flags,*[str(n/(s+'.c')) for s in stems],str(ROOT/'test_twain_progress.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'))
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'));self.assertEqual(r.stdout,(case+' native progress passed; synthetic Windows UI only\n').encode());self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
