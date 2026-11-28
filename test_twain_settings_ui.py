"""ShowUI, private commands, preview/final results and lifetime boundaries."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=('preview','restore-axis','final','final-error','final-cancel','open-fail','open-uncertain','stale-command','idle-cancel','cancel-reentry','invalid-final','start-fail','start-uncertain','busy-command','busy-cancel','cancel-pending','collect-uncertain','wrong-generation','dirty','release-fail','finish-fail','view-fail','view-uncertain','error','cancelled','bad-page','close-uncertain')
CASES+=('raw-bw','raw-indexed')
CASES+=('preview-final',)
class SettingsLifecycle(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-settings-') as d:
   native=ROOT/'driver_reimplementation/native';out=Path(d)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file')],str(ROOT/'test_twain_settings_ui.c'),'-o',str(out)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
   for case in CASES:
    with self.subTest(case=case):
     r=subprocess.run([str(out),case],capture_output=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,(case+' settings lifecycle passed; synthetic only\n').encode());self.assertFalse(r.stderr)
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
