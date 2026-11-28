"""Prevent loss of the queue shutdown notification between stop check/reset."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
from test_language_monitor_workers import SOURCES
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
class QueueStop(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-queue-stop-') as name:
            binary=Path(name)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-pthread','-ffp-contract=off','-I'+str(NATIVE),*flags,
                  *(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_language_monitor_queue_stop.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=90);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary),'race'],capture_output=True,timeout=10)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            self.assertEqual(r.stdout,b'race language monitor queue stop passed; controlled pthread interleaving only\n')
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
