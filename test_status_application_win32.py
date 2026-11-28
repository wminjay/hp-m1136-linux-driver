"""Actual application loop/parameter/UI glue with a synthetic runtime boundary."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('basic','persistent','eof','fairness','quit','wait-fail','open-fail','join-fail','release-fail','parse-fail')
SOURCES=('status_ews.c','status_ews_win32.c','status_runtime.c','status_controller.c','status_controller_win32.c','status_gui_win32.c','status_application_win32.c')
class StatusApplication(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-status-app-') as directory:
            binary=Path(directory)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,
                  *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_status_application_win32.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status application passed; synthetic runtime and GUI boundary only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
