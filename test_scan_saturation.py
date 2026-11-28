"""Actual independent saturation against acquired row and palette instructions."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-saturation'
MESSAGE=b'3 exact saturation, flags, in-place and validation groups passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'saturation-cases.json').read_bytes());wire=(HERE/'original-saturation-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x31544153,len(rows)))
    for row in rows:
        expected=wire[row['offset']:row['offset']+row['bytes']];assert hashlib.sha256(expected).hexdigest()==row['sha256'];raw=bytes.fromhex(row['input']);data.extend(struct.pack('<3i',row['mode']=='palette',row['level'],len(raw)));data.extend(raw)
    return bytes(data),wire
class Saturation(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-saturation-') as td:
            n=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),str(n/'scan_saturation.c'),str(ROOT/'test_scan_saturation.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,MESSAGE)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
