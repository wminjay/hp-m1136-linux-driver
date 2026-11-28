"""Native HTTP shared mapping ownership, handshake and confirmed shutdown."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
from test_language_monitor_ipc import SOURCES as IPC_SOURCES
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=(*IPC_SOURCES,'language_monitor_shared.c')
CASES=('invalid','init-close','mapping-fail','view-fail','query-fail','region-short','region-readonly','region-private','region-base',
       'magic','document','pid-zero','peer-fail','peer-dead','peer-race','header-race','security-fail','security-peer-fail','owner-map','owner-peer','owner-event',
       'event-fail1','event-fail2','event-fail3','event-fail4','event-fail5','event-empty','event-long','event-alias',
       'pump-stop','process-exit','pump-read','pump-write','pump-both','pump-short','pump-zero','range-offset','range-length','range-wrap','range-metadata',
       'header-changed','read-error','write-error','overcount','wait-fail','reset-fail','reply-fail','thread-fail','join-timeout','join-observation-fail','thread-close-fail','descriptor-close-fail','close-fail','unmap-fail','stop-priority','stress')
class Shared(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-shared-') as name:
            binary=Path(name)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(NATIVE),*flags,
                  *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_shared.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=90);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' language monitor shared passed; pthread mapping model only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
