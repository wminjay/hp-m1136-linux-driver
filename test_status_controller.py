"""Status routing, settings and five-cartridge history against acquired contracts."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
ROUTES=((41100,0,1),(41000,1,1),(41900,2,1),(40120,3,1),(10209,4,0),(10219,30,0),(10300,31,0),
        (40600,5,0),(10512,6,0),(10403,7,0),(40017,8,0),(40010,29,0),(40625,32,0),
        (50021,9,1),(50012,10,1),(30201,11,1),(50003,14,1),(50007,15,1),(50008,16,1),
        (50025,17,1),(50005,18,1),(50020,12,1),(40020,19,1),(40021,20,1),(42002,21,1),
        (42001,23,1),(42000,22,1),(40608,24,1),(1,25,0),(100000,26,1),(100001,27,1),(10500,28,1))
CASES=tuple('route-%d-%d-%d'%r for r in ROUTES)+('invalid','codec','init-names','mask-missing','mask-open-fail','mask-query-fail','text-fail',
       'disabled','mask-all-off','mask-info-off','mask-errors-off','wrong-printer','serial','serial-evict','serial-save-fail',
       'cooldown','cooldown-boundary','flag-suppress','genuine-suppress','missing-cart','device-cancel','unknown',
       'settings','settings-partial','show-fail','hide-fail','dedupe','end-auto','end-persistent','stale-dismiss','dismiss')
class StatusController(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-controller-') as directory:
            binary=Path(directory)/'fixture'
            argv=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DLM_TEST_API','-I'+str(NATIVE),*flags,
                  str(NATIVE/'status_controller.c'),str(ROOT/'test_status_controller.c'),'-o',str(binary)]
            r=subprocess.run(argv,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=10)
                    self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                    self.assertEqual(r.stdout,(case+' status controller passed\n').encode())
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
