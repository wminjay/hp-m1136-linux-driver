"""Actual original row-copy, packed-bit and EndPage vectors, both copy aliases."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/scan-crop'
MESSAGE=b'original crop pixels, packed tails and receiver geometry passed; no device I/O\n'
def source(w,h,pixel,seed):
    logical=(w*(1,8,24,8)[pixel]+7)//8;stride=(logical+3)&~3
    return b''.join(bytes((x*37+y*79+seed*13+11)&255 for x in range(logical))+b'\xe7'*(stride-logical) for y in range(h)),stride
def corpus(kind):
    rows=json.loads((HERE/(kind+'-cases.json')).read_bytes());gold=(HERE/('original-'+kind+'-vectors.bin')).read_bytes();data=bytearray();expected=bytearray()
    for r in rows:
        raw=gold[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(raw).hexdigest()==r['sha256'];expected.extend(raw)
        if kind=='receiver':data.extend(struct.pack('<4I4i',r['width'],r['height'],r['rows'],r['dpi'],*r['default']))
        else:
            pixels,stride=source(r['width'],r['height'],r['pixel'],r['seed']);data.extend(struct.pack('<6I4iI',r['width'],r['height'],r['pixel'],r['dpi'],r['mode'],r['seed'],*r['rect'],stride)+pixels)
    return bytes(data),bytes(expected)
class Crop(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-crop-') as folder:
            binary=Path(folder)/'test';native=ROOT/'driver_reimplementation/native';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'scan_crop.c'),str(ROOT/'test_scan_crop.c'),'-o',str(binary)],capture_output=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,MESSAGE,b''))
            for kind in ('pixel','mils','receiver'):
                data,expected=corpus(kind);r=subprocess.run([str(binary),'--receiver' if kind=='receiver' else '--vectors'],input=data,capture_output=True,timeout=60)
                self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                if r.stdout!=expected:
                    first=next((i for i,(a,b) in enumerate(zip(r.stdout,expected)) if a!=b),min(len(r.stdout),len(expected)))
                    rows=json.loads((HERE/(kind+'-cases.json')).read_bytes());case=next((i for i,v in enumerate(rows) if v['offset']<=first<v['offset']+v['bytes']),None)
                    self.fail(f'{kind} first mismatch byte {first}, case {case}, got {r.stdout[first:first+20].hex()}, expected {expected[first:first+20].hex()}')
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
