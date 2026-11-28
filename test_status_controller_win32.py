"""Spooler settings, exact v4 registry data and retained cleanup ownership."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('invalid','read','read-missing','read-open-fail','read-query-fail','read-type','read-size','read-close-fail','write','write-fail','write-close-fail',
       'cart-load','cart-version','cart-size','cart-missing','cart-save','cart-save-fail','cart-close-fail','acp','utf16','text-limit','time')+tuple('ews-'+s for s in (
       'query','zero','missing','query-fail','write-fail','read-fail','cancel','cancel-fail','query-existing','history-fail','repeat-success'))
class StatusServices(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-status-services-') as directory:
            binary=Path(directory)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,
                  str(NATIVE/'status_ews.c'),str(NATIVE/'status_ews_win32.c'),str(NATIVE/'status_controller.c'),str(NATIVE/'status_controller_win32.c'),str(ROOT/'test_status_controller_win32.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status Windows services passed; synthetic APIs only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
