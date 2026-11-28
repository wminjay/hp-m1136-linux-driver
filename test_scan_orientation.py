"""Original pixel/selection/ratio corpus replay and portable ownership checks."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-orientation'
def corpus():
    cases=json.loads((HERE/'cases.json').read_bytes());wire=(HERE/'original-vectors.bin').read_bytes();assert len(cases)==8000 and hashlib.sha256(wire).hexdigest()=='d36caebddbe09a930aa0d1787e040286ba75d172fb3d6070215465c547203875';data=bytearray(struct.pack('<II',0x3149524f,len(cases)));expected=bytearray()
    for c in cases:
        k=c['kind'];a=c['input'];gold=wire[c['offset']:c['offset']+c['bytes']];assert hashlib.sha256(gold).hexdigest()==c['sha256'];payload=b''
        if k=='pixels':payload=bytes.fromhex(a['source']);args=[0,a['pixel'],a['w'],a['h'],a['flag'],len(payload)]
        elif k=='to':args=[1,*a['bounds'],a['w'],a['h'],a['flag'],*a['roi']]
        elif k in ('from','move'):args=[2 if k=='from' else 4,*a['bounds'],a['w'],a['h'],a['flag'],*a['rect'],*a.get('prior',[0]*4),*a.get('roi',[0]*4)]
        else:args=[3,*a['clip'],*a['minimum'],a['handle'],a['rw'],a['rh'],*a['rect']]
        data.extend(struct.pack('<20i',*args,*([0]*(20-len(args)))));data.extend(payload);valid=a.get('valid',True);out=gold if valid else b'\x78\x56\x34\x12'*4;expected.extend(struct.pack('<II',0 if valid else 10,len(out)));expected.extend(out)
    return bytes(data),bytes(expected)
class Orientation(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-orientation-') as d:
            native=ROOT/'driver_reimplementation/native';binary=Path(d)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'scan_orientation.c'),str(native/'twain_selection.c'),str(ROOT/'test_scan_orientation.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,b'9 orientation pixels, composition, bounds and constrained geometry groups passed; synthetic only\n');self.assertFalse(r.stderr)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
