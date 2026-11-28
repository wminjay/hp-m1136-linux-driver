"""Replay acquired original instructions against independent portable geometry."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
HERE=ROOT/'analysis/reimplementation/twain-selection'
def corpus():
    cases=json.loads((HERE/'cases.json').read_text());wire=(HERE/'original-vectors.bin').read_bytes()
    assert len(cases)==2544 and hashlib.sha256(wire).hexdigest()=='750e0fdcb4791713e802bfc5325772fea3509c139bd70030582df29c0c92714f'
    data=bytearray(struct.pack('<II',0x31565354,len(cases)));expected=bytearray();sentinel=0x12345678
    for case in cases:
        kind=case['kind'];a=case['input'];raw=wire[case['offset']:case['offset']+case['bytes']];assert hashlib.sha256(raw).hexdigest()==case['sha256'];v=list(struct.unpack('<'+'i'*(len(raw)//4),raw))
        if kind=='map':args=[0,*a]
        elif kind=='to':args=[1,*a['bounds'],a['w'],a['h'],*a['roi']]
        elif kind in ('from','move'):args=[2 if kind=='from' else 4,*a['bounds'],a['w'],a['h'],*a['rect'],*a.get('prior',[0]*4),*a.get('roi',[0]*4)]
        else:args=[3,*a['clip'],*a['minimum'],a['handle'],*a['rect']]
        data.extend(struct.pack('<20i',*args,*([0]*(20-len(args)))))
        valid=a.get('valid',True) if isinstance(a,dict) else True;out=(v+[sentinel]*6)[:6] if valid else [sentinel]*6;expected.extend(struct.pack('<7i',0 if valid else 10,*out))
    return bytes(data),bytes(expected)
class Selection(unittest.TestCase):
    def build(self,d,flags):
        native=ROOT/'driver_reimplementation/native';binary=Path(d)/'selection';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'twain_selection.c'),str(ROOT/'test_twain_selection.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);return binary
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-selection-') as d:
            binary=self.build(d,flags);r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,b'8 selection geometry, parsing and ownership groups passed; synthetic only\n');self.assertFalse(r.stderr)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,expected);self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
