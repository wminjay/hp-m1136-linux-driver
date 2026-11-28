"""Original raw layout vectors and acquisition boundary integration."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
HERE=ROOT/'analysis/reimplementation/twain-layout-roi'
MESSAGE=b'raw Size source publication, Layout and scan endpoint boundaries passed; no device I/O\n'
STEMS=('twain_core','twain_scan_settings','twain_dib','twain_file')
def corpus(kind):
    rows=json.loads((HERE/(kind+'-cases.json')).read_bytes());gold=(HERE/('original-'+kind+'-vectors.bin')).read_bytes();inputs=bytearray();expected=bytearray()
    for r in rows:
        raw=gold[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(raw).hexdigest()==r['sha256']
        if kind=='layout':inputs.extend(struct.pack('<8i',*r['rect'],r['unit'],r['dpi'],r['state'],r['selected']))
        else:inputs.extend(struct.pack('<6i',*r['rect'],r['maximum_right'],r['feeder']))
        expected.extend(raw)
    return bytes(inputs),bytes(expected)
def request_corpus():
    rows=json.loads((HERE/'wire-cases.json').read_bytes());gold=(HERE/'original-wire-vectors.bin').read_bytes();inputs=bytearray();expected=bytearray()
    for r in rows:
        if r['feeder'] or r['maximum_right']!=850:continue
        raw=gold[r['offset']:r['offset']+16];t,l,b,right=struct.unpack('<4i',raw)
        valid=min(t,l,b,right)>=0 and t<b and l<right and b<=1169 and right<=850
        inputs.extend(struct.pack('<6i',*r['rect'],850,0));expected.extend(struct.pack('<I',0 if valid else 10)+(raw if valid else b'\xa5'*16))
    return bytes(inputs),bytes(expected)
class Native(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-raw-roi-') as temp:
            binary=Path(temp)/'test';native=ROOT/'driver_reimplementation/native'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_roi.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            for args,data,wanted in (([],None,MESSAGE),(['--layout'],*corpus('layout')),(['--wire'],*corpus('wire')),(['--request'],*request_corpus())):
                r=subprocess.run([str(binary),*args],input=data,capture_output=True,timeout=60)
                self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                if r.stdout!=wanted:
                    stride=28 if args==['--layout'] else 20 if args==['--request'] else 16
                    first=next((i for i,(a,b) in enumerate(zip(r.stdout,wanted)) if a!=b),min(len(r.stdout),len(wanted)))
                    self.fail(f'{args}: first mismatch row {first//stride}, actual={r.stdout[first//stride*stride:(first//stride+1)*stride].hex()}, expected={wanted[first//stride*stride:(first//stride+1)*stride].hex()}')
    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
