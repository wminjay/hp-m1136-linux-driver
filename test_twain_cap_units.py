"""Original unit container semantics and process-name routing; synthetic only."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
class Compatibility(unittest.TestCase):
    def fixture(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-unit-contract-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),
                  *(str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file')),
                  str(ROOT/'test_twain_cap_units.c'),'-o',str(binary)]
            r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            self.assertEqual(r.stdout,b'10 TWAIN unit compatibility groups passed; synthetic inputs only\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.fixture(['-O2'])
    def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
