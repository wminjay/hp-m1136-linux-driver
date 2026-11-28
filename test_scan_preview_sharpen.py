"""Original Apply branch, all levels and exact floating-point corner cases."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-preview-sharpen'
MESSAGE=b'Preview sharpen compensation, floating-point boundaries and validation passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'level-cases.json').read_bytes());gold=(HERE/'original-level-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x314c5350,len(rows)))
    for r in rows:
        expected=gold[r['offset']:r['offset']+4];assert hashlib.sha256(expected).hexdigest()==r['sha256'];data.extend(struct.pack('<4i',r['level'],r['height'],r['master'],r['pixel']))
    return bytes(data),gold
class PreviewSharpen(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-preview-level-') as td:
            native=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'scan_preview_sharpen.c'),str(ROOT/'test_scan_preview_sharpen.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,MESSAGE)
            data,wanted=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,wanted)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
