"""Owned edit records against bounded original get/clear/append executions."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
MESSAGE=b'6 owned edit record, order, capacity, orientation, lifecycle and atomicity groups passed; synthetic only\n'
STEMS=('twain_core','twain_scan_settings','twain_dib','twain_file','scan_orientation')
def corpus():
    raw=(ROOT/'analysis/reimplementation/twain-live-preview/original-order-cases.json').read_bytes()
    assert hashlib.sha256(raw).hexdigest()=='72f9fddb22911bbba4dab6a684c770b08fe249474a4f4a9ff9f712f7c343c5ef'
    rows=json.loads(raw);assert len(rows)==1001;data=bytearray(struct.pack('<II',0x31445245,len(rows)));expected=bytearray()
    def emit(out,records):
        out.extend(struct.pack('<I',len(records)))
        for k,v in records:out.extend(struct.pack('<Ii',k,v))
    for r in rows:
        data.extend(struct.pack('<IIii',len(r['records']),r['kind'],r['value'],r['default']))
        for k,v in r['records']:data.extend(struct.pack('<Ii',k,v))
        expected.extend(struct.pack('<i',r['get']));emit(expected,r['cleared']);emit(expected,r['added'])
    return bytes(data),bytes(expected)
class EditOrder(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-edit-order-') as d:
            native=ROOT/'driver_reimplementation/native';binary=Path(d)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_scan_edit_order.c'),'-o',str(binary)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,MESSAGE);self.assertFalse(r.stderr)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
