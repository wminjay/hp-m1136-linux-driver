"""Native named pipe ownership and framing, using real pthreads and fake APIs."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c',
         'language_monitor_stream.c','language_monitor_stream_win32.c','language_monitor_end.c',
         'language_monitor_system.c','language_monitor_reply.c','language_monitor_reader.c',
         'language_monitor_workers.c','language_monitor_ipc.c')
CASES=('invalid','header','descriptor-fail','create-fail','event-fail','thread-fail',
       'empty','connect-fail','async-connect','connected-race','disabled','references',
       'attach-busy','completion','forwarding','worker','normal','async-write',
       'broken-header','broken-payload','short-header','short-payload','overcount',
       'timeout','cancel-pending','close-fail','free-fail','attach-twice','bad-payload',
       'stop-reobserve','stop-exit-fail','stop-close-fail','accept-cancel-pending',
       'wait-fail','concurrent','worker-completion')
class IPC(unittest.TestCase):
    def scenarios(self,options):
        with tempfile.TemporaryDirectory(prefix='m1136-ipc-') as d:
            exe=Path(d)/'fixture'
            cmd=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API',
                 '-pthread','-ffp-contract=off',*options,'-I'+str(NATIVE),
                 *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_ipc.c'),'-o',str(exe)]
            r=subprocess.run(cmd,capture_output=True,timeout=90)
            self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(exe),case],capture_output=True,timeout=15)
                    self.assertEqual(r.returncode,0,r.stderr.decode())
                    self.assertEqual(r.stderr,b'')
                    self.assertEqual(r.stdout,(case+' language monitor IPC passed; pthread pipe model only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
