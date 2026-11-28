"""Original Size-panel numeric arguments and real C-locale CRT strings."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-size-edit'
MESSAGE=b'original four-unit dimension math, legacy decimal rounding and atomicity passed; synthetic only\n'
def corpus(prefix='dimension'):
    folder=ROOT/'analysis/reimplementation/twain-output-dimensions' if prefix=='format' else HERE;rows=json.loads((folder/(prefix+'-cases.json')).read_bytes());gold=(folder/('original-'+prefix+'-vectors.bin')).read_bytes();wire=bytearray(struct.pack('<I',len(rows)))
    for r in rows:
        raw=gold[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(raw).hexdigest()==r['sha256']
        wire.extend(bytes.fromhex(r['bits']) if prefix=='format' else struct.pack('<7I',r['width'],r['height'],r['dpi'],r['percent'],r['unit'],r['rotated'],r['legal']))
    return bytes(wire),gold
class Dimensions(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-dimensions-') as folder:
            native=ROOT/'driver_reimplementation/native';binary=Path(folder)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'twain_dimensions.c'),str(ROOT/'test_twain_dimensions.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,MESSAGE,b''))
            for prefix,mode in [('dimension','--vectors'),('format','--format')]:
                wire,gold=corpus(prefix);r=subprocess.run([str(binary),mode],input=wire,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,gold)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
