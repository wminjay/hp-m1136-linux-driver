"""Original ApplyScaling instruction references; bounded independent planner."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
HERE=ROOT/'analysis/reimplementation/twain-output-scale'
MESSAGE=b'output scale factor, tolerance, rounding and atomicity passed; no device I/O\n'
def corpus():
    rows=json.loads((HERE/'extent-cases.json').read_bytes());gold=(HERE/'original-extent-vectors.bin').read_bytes()
    wire=bytearray(struct.pack('<I',len(rows)));expected=bytearray()
    for r in rows:
        raw=gold[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(raw).hexdigest()==r['sha256']
        resize,w,h=struct.unpack('<3I',raw);cc=2 if w>65535 or h>65535 else 10 if not w or not h else 0
        wire.extend(struct.pack('<4Ii',r['width'],r['height'],r['source_dpi'],r['output_dpi'],r['percent']))
        expected.extend(struct.pack('<4I',cc,*((0xa5a5a5a5,)*3 if cc else (w,h,resize))))
    return bytes(wire),bytes(expected)
class Scale(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-output-scale-') as folder:
            binary=Path(folder)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(ROOT/'driver_reimplementation/native'),str(ROOT/'test_scan_output_scale.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,MESSAGE,b''))
            wire,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=wire,capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
