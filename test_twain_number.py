"""Independent legacy Size numeric parser against the actual original CRT."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-size-parser'
MESSAGE=b'legacy UTF16 numeric prefixes, decimal powers, subnormal rounding, Unicode delegation and atomicity passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'number-cases.json').read_bytes());gold=(HERE/'original-number-vectors.bin').read_bytes();wire=bytearray(struct.pack('<I',len(rows)))
    for row in rows:
        raw=gold[row['offset']:row['offset']+row['bytes']];assert hashlib.sha256(raw).hexdigest()==row['sha256'];text=row['text'].encode('utf-16-le',errors='surrogatepass');wire.extend(struct.pack('<2I',len(text)//2,row['callback_calls'])+text)
    return bytes(wire),gold
class Number(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-number-') as folder:
            native=ROOT/'driver_reimplementation/native';binary=Path(folder)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),str(native/'twain_number.c'),str(ROOT/'test_twain_number.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,MESSAGE,b''))
            wire,gold=corpus();r=subprocess.run([str(binary),'--vectors'],input=wire,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            if r.stdout!=gold:
                rows=json.loads((HERE/'number-cases.json').read_bytes())
                for i in range(len(gold)//8):
                    if r.stdout[8*i:8*i+8]!=gold[8*i:8*i+8]:self.fail(f'original number mismatch at case{i}: {rows[i]} expected={gold[8*i:8*i+8].hex()} actual={r.stdout[8*i:8*i+8].hex()}')
            self.assertEqual(r.stdout,gold)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
