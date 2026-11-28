"""One native Linux EWS request and cleanup, using a synthetic device layer."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('invalid','success','open-fail','open-no-object','write-fail','write-unknown','write-short','read-fail','close-fail','dispose-fail')
class StatusEWSLinux(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-ews-linux-') as directory:
            binary=Path(directory)/'fixture'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(NATIVE),str(NATIVE/'status_ews.c'),str(NATIVE/'status_ews_linux.c'),str(ROOT/'test_status_ews_linux.c'),'-o',str(binary)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status EWS Linux passed; synthetic DU only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
