"""Palette-aware stream versus actual SDK conversion, filtering and dithering."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-sharpen'
STEMS=('scan_sharpen','scan_sharpen_indexed','scan_indexed')
MESSAGE=b'3 palette-aware sharpening, stream boundaries and validation groups passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'indexed-cases.json').read_bytes());gold=(HERE/'original-indexed-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x31494853,3*len(rows)));expected=bytearray()
    for row in rows:
        raw=bytes.fromhex(row['input']);palette=bytes.fromhex(row['palette']);out=gold[row['offset']:row['offset']+row['bytes']];assert hashlib.sha256(out).hexdigest()==row['sha256'];packed=(row['w']*row['bits']+7)//8
        for padding in (0,1,3):
            stride=packed+padding;source=bytearray();target=bytearray()
            for y in range(row['h']):
                fill=bytes((0xe7+y+j)&255 for j in range(padding));source.extend(raw[y*packed:(y+1)*packed]+fill);target.extend(out[y*packed:(y+1)*packed]+fill)
            data.extend(struct.pack('<7i',row['w'],row['h'],row['pixel'],stride,row['level'],len(palette)//4,len(source)));data.extend(palette);data.extend(source);expected.extend(target)
    return bytes(data),bytes(expected)
class IndexedSharpen(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-sharpen-indexed-') as td:
            native=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_scan_sharpen_indexed.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,MESSAGE)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
