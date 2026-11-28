"""Full preview retains raw pixels and recomputes acquired ordered edits."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
from test_scan_edit_pipeline import STEMS as EDIT_STEMS
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-edit-pipeline'
STEMS=('scan_preview_edit','scan_color_edit','twain_dib','scan_preview_sharpen',*EDIT_STEMS)
MESSAGE=b'Retained preview spatial/color order, recomputation and validation passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'preview-cases.json').read_bytes());gold=(HERE/'original-preview-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x32565053,len(rows)));expected=bytearray()
    for r in rows:
        out=gold[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(out).hexdigest()==r['sha256'];raw=bytes.fromhex(r['input']);data.extend(struct.pack('<11i',r['w'],r['h'],r['stride'],r['source'],r['target'],r['xfer'],r['brightness'],r['contrast'],len(r['records']),len(raw),0))
        for k,v in r['records']:data.extend(struct.pack('<Ii',k,v))
        data.extend(raw);expected.extend(out)
    return bytes(data),bytes(expected)
def master_corpus(percent=None):
    here=ROOT/'analysis/reimplementation/twain-preview-sharpen';rows=json.loads((here/'preview-cases.json').read_bytes());gold=(here/'original-preview-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x33565053,len(rows)));expected=bytearray()
    for r in rows:
        out=gold[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(out).hexdigest()==r['sha256'];raw=bytes.fromhex(r['input']);records=r['records']+([] if percent is None else [[6,percent]]);data.extend(struct.pack('<12i',r['w'],r['h'],r['stride'],r['source'],r['target'],r['xfer'],r['brightness'],r['contrast'],len(records),len(raw),0,r['master']))
        for k,v in records:data.extend(struct.pack('<Ii',k,v))
        data.extend(raw);expected.extend(out)
    return bytes(data),bytes(expected)
class FullPreview(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-preview-pipeline-') as td:
            native=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_scan_preview_pipeline.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,MESSAGE)
            for make in (corpus,master_corpus,lambda:master_corpus(50),lambda:master_corpus(600)):
                data,wanted=make();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,wanted)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
