"""Original status-server message fields, bounded framing and filtering."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('invalid','header','bad-magic','truncated-header','truncated-body','overflow','filter','callback-fail','reentry',
       'ansi-names','wide-names','ansi-doc','wide-doc','job','severity-status','status','job-default','status-default',
       'missing-terminator','wide-odd','raw-job-event','unknown','empty','oem','small-budget','cap','maximum-declared',
       'serial','serial-negative','serial-wrap','serial-invalid','media','media-empty','media-none','media-far-quote','concatenated')
class StatusMessage(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-status-') as name:
            binary=Path(name)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,
                  str(NATIVE/'status_message.c'),str(ROOT/'test_status_message.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status message passed; byte model only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
