"""Original scanned vector sequences and current pointer/ownership boundaries."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/scan-image-list'
MESSAGE=b'scanned image list, ownership, pointer and quarantine boundaries passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'cases.json').read_bytes());gold=(HERE/'original-vectors.bin').read_bytes();data=bytearray();expected=bytearray()
    for r in rows:
        raw=gold[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(raw).hexdigest()==r['sha256'];data.extend(struct.pack('<2I',r['op'],r['arg']));expected.extend(raw)
    return bytes(data),bytes(expected)
class Images(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-image-list-') as folder:
            native=ROOT/'driver_reimplementation/native';binary=Path(folder)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),str(native/'scan_image_list.c'),str(ROOT/'test_scan_image_list.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for args,data,expected in (([],None,MESSAGE),(['--vectors'],*corpus())):
                r=subprocess.run([str(binary),*args],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                if r.stdout!=expected:
                    i=next((i for i,(a,b) in enumerate(zip(r.stdout,expected)) if a!=b),min(len(r.stdout),len(expected)));self.fail(f'{args}: first mismatch byte{i},actual={r.stdout[i:i+32].hex()},expected={expected[i:i+32].hex()}')
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
