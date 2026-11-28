"""Fixed sibling status UI launch, identity selection and joined ownership models."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
from test_language_monitor_workers import SOURCES as WORKER_SOURCES
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=(*WORKER_SOURCES,'language_monitor_launch.c')
CASES=('invalid','plan','plan-unicode','plan-root','plan-invalid','self','caller','caller-no-fallback',
       'thread-denied','thread-service','thread-session0','no-user','service','session0',
       'console','console-none','console-zero','console-denied','console-wrong','console-service',
       'console-switch','system-thread','token-invalid','token-session-fail','duplicate-fail',
       'duplicate-uncertain','open-uncertain','thread-fail','worker-user','environment-fail',
       'environment-null','environment-uncertain','destroy-fail','process-fail','process-uncertain',
       'process-partial','fallback','fallback-fail','fallback-uncertain','identity-change','busy',
       'source-close-fail','child-thread-close-fail','child-process-close-fail','primary-close-fail',
       'join-wait-fail','join-exit-fail','join-close-fail','two-jobs')
class Launch(unittest.TestCase):
    def scenarios(self,flags,cases=CASES):
        with tempfile.TemporaryDirectory(prefix='m1136-launch-') as name:
            binary=Path(name)/'fixture'
            cmd=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread',
                 '-ffp-contract=off','-I'+str(NATIVE),*flags,*(str(NATIVE/n) for n in SOURCES),
                 str(ROOT/'test_language_monitor_launch.c'),'-o',str(binary)]
            r=subprocess.run(cmd,capture_output=True,timeout=90);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in cases:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15)
                    self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' language monitor launch passed; pthread Win32 model only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def test_threads(self):self.scenarios(['-O1','-fsanitize=thread'],('self','caller','console','fallback','busy','two-jobs'))
if __name__=='__main__':unittest.main()
