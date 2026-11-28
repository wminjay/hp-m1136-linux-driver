"""Status receiver thread, GUI leases, queue/event races and confirmed cleanup."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
CASES=('invalid','basic','copy-media','filtered','async','receive-only','cs-fail','event-fail','alloc-fail','open-fail','mode-fail',
       'thread-fail','queue-budget','node-alloc-fail','wake-fail','read-error','partial-eof','unknown-read','pending-stop','join-timeout',
       'join-observe','thread-close-fail','close-event-fail','lease-blocks-close','foreign-release','release-fail','fifo','two-consumers','request','ready-reset','wake-race','lease-budget','stop-wake-race')
SOURCES=('status_message.c','status_message_win32.c','status_runtime.c','status_runtime_win32.c')
class StatusOwner(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-status-owner-') as directory:
            binary=Path(directory)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-I'+str(NATIVE),*flags,
                  *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_status_runtime_win32.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status runtime owner passed; pthread WinAPI model only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
