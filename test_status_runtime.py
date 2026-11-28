"""Original option grammar and immutable message lifetimes for the status app."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('invalid','tokens-basic','flags','special-flags','empty-key','empty-value','duplicates','first-equals','case',
       'decimal-negative','decimal-wrap','decimal-space','decimal-invalid-duplicate','single','line-original','line-corrected',
       'line-tabs','line-quotes','long-input','property-cap','clone-raw','clone-media','clone-empty','clone-invalid','clone-overlap','clone-short')
class StatusRuntime(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-status-runtime-') as directory:
            binary=Path(directory)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,
                  str(NATIVE/'status_message.c'),str(NATIVE/'status_runtime.c'),str(ROOT/'test_status_runtime.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status runtime core passed\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
