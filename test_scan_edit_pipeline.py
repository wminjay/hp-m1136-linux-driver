"""Ordered spatial/color pipeline against independently acquired SDK components."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-edit-pipeline'
STEMS=('scan_edit_pipeline','scan_orientation','scan_edit_color','scan_contrast','scan_saturation','scan_sharpen','scan_sharpen_indexed','scan_indexed')
MESSAGE=b'Ordered spatial/color edits, intermediate bounds and validation passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'pipeline-cases.json').read_bytes());gold=(HERE/'original-pipeline-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x31504553,len(rows)));expected=bytearray()
    for row in rows:
        raw=bytes.fromhex(row['input']);palette=bytes.fromhex(row['palette']);records=row['records'];out=gold[row['offset']:row['offset']+row['bytes']];assert hashlib.sha256(out).hexdigest()==row['sha256']
        data.extend(struct.pack('<10I',row['w'],row['h'],row['pixel'],row['stride'],row['x_dpi'],row['y_dpi'],len(palette)//4,len(records),len(raw),0));data.extend(palette)
        for k,v in records:data.extend(struct.pack('<Ii',k,v))
        data.extend(raw);expected.extend(out)
    return bytes(data),bytes(expected)
class OrderedPipeline(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-edit-pipeline-') as td:
            native=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_scan_edit_pipeline.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,MESSAGE)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
