"""Actual original numeric tracker and no-preview focus paths against C."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-size-ui'
MESSAGE=b'original numeric tracker resize, no-preview physical bounds and retained mils ratio passed; synthetic only\n'
def corpus(kind):
    rows=json.loads((HERE/(kind+'-cases.json')).read_bytes());gold=(HERE/('original-'+kind+'-vectors.bin')).read_bytes();wire=bytearray(struct.pack('<I',len(rows)))
    for r in rows:
        assert hashlib.sha256(gold[r['offset']:r['offset']+r['bytes']]).hexdigest()==r['sha256']
        if kind=='edit':wire.extend(struct.pack('<I',r['mode'])+bytes.fromhex(r['input'])+struct.pack('<2d8i',*r['physical'],*r['bounds'],*r['tracker']))
        elif kind=='tracker':wire.extend(struct.pack('<8i2d2I',*r['bounds'],*r['tracker'],*r['factors'],*r['minimum']))
        else:wire.extend(struct.pack('<4I',r['width'],r['height'],r['percent'],r['orientation']))
    return bytes(wire),gold
class SizeUI(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-size-ui-') as folder:
            native=ROOT/'driver_reimplementation/native';binary=Path(folder)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'twain_size_edit.c'),str(native/'twain_selection.c'),str(ROOT/'test_twain_size_ui.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,MESSAGE,b''))
            for kind,mode in [('edit','--edits'),('tracker','--trackers'),('ratio','--ratios')]:
                wire,gold=corpus(kind);r=subprocess.run([str(binary),mode],input=wire,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
                if r.stdout!=gold:
                    rows=json.loads((HERE/(kind+'-cases.json')).read_bytes())
                    for row in rows:
                        at,n=row['offset'],row['bytes']
                        if r.stdout[at:at+n]!=gold[at:at+n]:self.fail(f'{kind} mismatch at {row}: expected={gold[at:at+n].hex()} actual={r.stdout[at:at+n].hex()}')
                self.assertEqual(r.stdout,gold)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
