"""Native worker lifecycle with real pthread concurrency and synthetic Win32 APIs."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=('language_monitor_base.c','language_monitor_win32.c','language_monitor_pjl.c','language_monitor_stream.c','language_monitor_stream_win32.c','language_monitor_end.c','language_monitor_system.c','language_monitor_reply.c','language_monitor_reader.c','language_monitor_workers.c')
CASES=('invalid',*(f'event-fail-{n}' for n in range(1,4)),'queue-create-fail','idle','start-stop','cancel-missing','cancel-fail','priority','reader-create-fail','close-busy','bind-invalid','named-end','early-end','deferred-end','deferred-cancel','early-cancel','unbound-copy','drain','read-error-drain','early-deferred-end','sync-end','two-jobs','unknown-job','defer-twice','defer-alloc-fail','join-timeout','join-wait-fail','join-exit-fail','join-close-fail','fatal-effect','read-over','snapshot-events','done-event-fail','reset-fail','queue-free-fail','queue-close-fail','done-close-fail','sync-close-fail','wake-close-fail','queue-wake-fail','concurrent-snapshot','stress')
class Native(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-workers-') as name:
            binary=Path(name)/'fixture';cmd=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(NATIVE),*flags,*(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_workers.c'),'-o',str(binary)]
            r=subprocess.run(cmd,capture_output=True,timeout=90);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in (*CASES,*(['stress']*19)):
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,(r.stdout+r.stderr).decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,(case+' language monitor workers passed; pthread Win32 model only\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
