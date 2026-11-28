"""Actual TWAIN core unit negotiation, coordinates, snapshots and ownership."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;NATIVE=ROOT/'driver_reimplementation/native'
SOURCES=('twain_core.c','twain_scan_settings.c','twain_dib.c','twain_file.c')
class Units(unittest.TestCase):
    def scenarios(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-twain-units-') as name:
            binary=Path(name)/'fixture';cmd=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(NATIVE),*(str(NATIVE/n) for n in SOURCES),str(ROOT/'test_twain_units.c'),'-o',str(binary)]
            r=subprocess.run(cmd,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            self.assertEqual(r.stdout,b'12 TWAIN unit groups passed; synthetic snapshot only\n')
    def test_optimized(self):self.scenarios(['-O2'])
    def test_sanitizers(self):self.scenarios(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
