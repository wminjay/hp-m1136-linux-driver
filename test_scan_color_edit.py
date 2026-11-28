"""Color prepass and immutable preview against original component vectors."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-edit-order'
STEMS=('scan_color_edit','scan_preview_edit','scan_edit_color','scan_saturation','twain_dib','scan_contrast','scan_edit_pipeline','scan_orientation','scan_sharpen','scan_sharpen_indexed','scan_indexed','scan_preview_sharpen')
MESSAGE=b'4 inversion, channel, immutable preview and validation groups passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'color-cases.json').read_bytes());wire=(HERE/'original-color-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x314c4f43,len(rows)))
    for r in rows:
        gold=wire[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(gold).hexdigest()==r['sha256'];raw=bytes.fromhex(r['input']);data.extend(struct.pack('<13i',r['w'],r['h'],r['stride'],r['source'],r['target'],r['xfer'],r['brightness'],r['contrast'],r['invert'],*r['channels'],len(raw)));data.extend(raw)
    return bytes(data),wire
def lut_corpus():
    raw=(ROOT/'analysis/reimplementation/twain-brightness/original-sdk-luts.bin').read_bytes();assert hashlib.sha256(raw).hexdigest()=='41c7e5a6e4f228088b59cb63700fd60a6767ec55359b814a93d424d336a86bbe'
    return b''.join(raw[n:n+256]*3+raw[n:n+256][::-1]*3 for n in range(0,len(raw),256))
class ColorEdits(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-color-edit-') as td:
            n=ROOT/'driver_reimplementation/native';binary=Path(td)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(n),*[str(n/(s+'.c')) for s in STEMS],str(ROOT/'test_scan_color_edit.c'),'-o',str(binary)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            r=subprocess.run([str(binary)],capture_output=True,timeout=20);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,MESSAGE);self.assertFalse(r.stderr)
            for mode,data,wanted in [('--vectors',*corpus()),('--luts',None,lut_corpus())]:
                r=subprocess.run([str(binary),mode],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,wanted)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
