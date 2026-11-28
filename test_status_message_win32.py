"""Local pipe client ownership, exact framing, concurrent send and cancellation."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('invalid','bad-name','remote-name','parent-name','alloc-fail','event-fail1','event-fail2','event-fail3',
       'wait-fail1','wait-fail2','open-fail1','open-fail2','mode-fail','open-close','close-fail','free-fail',
       'basic','async','filter','oem-large','oem-cap','callback-fail','callback-request','callback-stop','reentry',
       'read-zero','read-error','read-over','reset-fail','wait-error','timeout','observe-996','observe-997','observe-6','observe-87',
       'truncated','stop','stop-unknown','concurrent','dual-stop','stop-fail','receive-only','write-short','write-over','write-error',
       'write-timeout','write-unknown','write-observe-6')
SOURCES=('status_message.c','status_message_win32.c')
class StatusClient(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-status-client-') as name:
            binary=Path(name)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-I'+str(NATIVE),*flags,
                  *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_status_message_win32.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status pipe client passed; synthetic Win32 and real pthreads only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
