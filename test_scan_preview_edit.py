"""Immutable preview edits against acquired SDK LUT and conversion outputs."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-live-preview'
def corpus():
    cases=json.loads((HERE/'cases.json').read_bytes());wire=(HERE/'original-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x31565053,len(cases)))
    for c in cases:
        assert hashlib.sha256(wire[c['offset']:c['offset']+c['bytes']]).hexdigest()==c['sha256'];raw=bytes.fromhex(c['input']);data.extend(struct.pack('<9i',c['w'],c['h'],c['stride'],c['source_pixel'],c['target_pixel'],c['xfer'],c['brightness'],c['contrast'],len(raw)));data.extend(raw)
    return bytes(data),wire
class PreviewEdit(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-preview-edit-') as d:
            native=ROOT/'driver_reimplementation/native';binary=Path(d)/'test';args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),*[str(native/(n+'.c')) for n in ('scan_preview_edit','scan_color_edit','scan_edit_color','scan_saturation','twain_dib','scan_contrast','scan_edit_pipeline','scan_orientation','scan_sharpen','scan_sharpen_indexed','scan_indexed','scan_preview_sharpen')],str(ROOT/'test_scan_preview_edit.c'),'-o',str(binary)];r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,b'5 immutable preview, palette, conversion, recomputation and validation groups passed; synthetic only\n');self.assertFalse(r.stderr)
            data,expected=corpus();r=subprocess.run([str(binary),'--vectors'],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,expected)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
