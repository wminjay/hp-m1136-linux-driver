"""Current source ownership/publication and original selected Layout corpus."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/selected-image-region'
STEMS=('twain_core','twain_scan_settings','twain_dib','twain_file')
MESSAGE=b'selected region ownership, receiver publication and original Layout passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'layout-cases.json').read_bytes());gold=(HERE/'original-layout-vectors.bin').read_bytes();data=bytearray();expected=bytearray()
    for r in rows:
        raw=gold[r['offset']:r['offset']+28];assert hashlib.sha256(raw).hexdigest()==r['sha256'];data.extend(struct.pack('<6i',*r['region'],r['unit'],r['dpi']));expected.extend(raw)
    return bytes(data),bytes(expected)
class Selected(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-selected-') as d:
            native=ROOT/'driver_reimplementation/native';binary=Path(d)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_selected.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for args,data,expected in (([],None,MESSAGE),(['--layout'],*corpus())):
                r=subprocess.run([str(binary),*args],input=data,capture_output=True,timeout=60);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,expected,b''))
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
