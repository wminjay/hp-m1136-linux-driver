"""Palette initialization, EnableDS ordering and synthetic GDI ownership."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
class PaletteInitTests(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-palette-init-') as d:
   native=ROOT/'driver_reimplementation/native';out=Path(d)/'test';args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DSW_TEST_API',*flags,'-I'+str(native),*[str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_palette_win32')],str(ROOT/'test_twain_palette_init.c'),'-o',str(out)]
   r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(out)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,b'15 TWAIN palette initialization and GDI ownership cases passed; synthetic only\n')
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
