"""Original monitor entry names, standard job lifecycle and retained ownership."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
from test_language_monitor_cache import SOURCES as CACHE_SOURCES
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=(*CACHE_SOURCES,'language_monitor_ipc.c','language_monitor_shared.c','language_monitor_launch.c','language_monitor_factory.c')
CASES=('table','monitor2','open-close','invalid-handle','data','multi-port','module-fail','self-fail',
       'lower-open-fail','lower-open-uncertain','lower-start-fail','special','unidirectional',
       'two-jobs','tcp','bidi','deferred','timeouts','timeout-fail','legacy','notify','close-fail','tcp-two-jobs','tcp-then-bidi',
       'request-pjl','request-app','request-pjl-suffix','request-app-suffix','request-near',
       'request-channel','request-start-fail','request-two-jobs','request-then-bidi','request-after-bidi','request-empty',
       'http','http-empty','http-two-jobs','http-after-bidi','http-then-bidi','http-channel','http-unidirectional','http-tcp','http-read995','http-write-fail','http-owner-reject','http-bad-range',
       'launch-self','launch-fail','launch-busy','launch-uncertain','launch-two-jobs','launch-disabled','launch-request','launch-http')
class Factory(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-factory-') as name:
            binary=Path(name)/'fixture'
            cmd=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API',
                 '-pthread','-ffp-contract=off','-I'+str(NATIVE),*flags,
                 *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_factory.c'),'-o',str(binary)]
            r=subprocess.run(cmd,capture_output=True,timeout=90);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=45)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' language monitor factory passed; synthetic spooler only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
