"""Ordered color records against acquired saturation and contrast components."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-saturation'
STEMS=('scan_edit_color','scan_saturation','scan_contrast')
MESSAGE=b'4 ordered color, explicit-zero, scalar compatibility and validation groups passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'ordered-cases.json').read_bytes());wire=(HERE/'original-ordered-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x314c4345,len(rows)))
    for r in rows:
        gold=wire[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(gold).hexdigest()==r['sha256'];raw=bytes.fromhex(r['input']);data.extend(struct.pack('<8i',r['mode']=='palette',r['w'],r['h'],r['stride'],r['count'],r['scalar_contrast'],len(r['records']),len(raw)))
        for k,v in r['records']:data.extend(struct.pack('<Ii',k,v))
        data.extend(raw)
    return bytes(data),wire
class OrderedColor(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-ordered-color-') as td:
            n=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),*[str(n/(s+'.c')) for s in STEMS],str(ROOT/'test_scan_edit_color.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,MESSAGE)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
