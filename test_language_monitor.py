"""Legacy monitor base lifecycle and actual Win32-adapter routes, with fakes."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=('normal','legacy','legacy-output','nt-output','channel','channel-output','channel-other-thread','invalid','unicode-zero-low','port-fail','port-dirty','port-null',
       'status-fail','status-dirty','status-close-fail','convert-fail','job-open-fail','job-open-dirty','start-fail','start-close-fail','job-close-fail','close-active',
       'write-fail','write-short','write-over','read-fail','read-over','data-zero','data-fail','data-over','end-fail','setjob-fail','suppress-sent','close-fail',
       'missing-start','missing-write','missing-read','missing-data','missing-close','reentrant','end-idle','timeout-slot-ignored',
       'win32','win32-invalid','win32-fallback','win32-no-module','win32-no-open','win32-no-close','win32-no-setjob')
class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-language-monitor-') as name:
            native=ROOT/'driver_reimplementation/native';binary=Path(name)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(native),*flags,
                  str(native/'language_monitor_base.c'),str(native/'language_monitor_win32.c'),str(ROOT/'test_language_monitor.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15)
                    self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' language monitor base passed; synthetic port/spooler only\n').encode())
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
