"""Compare independent Size edits with original DDX/focus/validator instructions."""
from pathlib import Path
import hashlib,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent;HERE=ROOT/'analysis/reimplementation/twain-size-edit'
MESSAGE=b'original Size focus commit, ratio, oriented anchors, tolerances and rejection atomicity passed; synthetic only\n'
def corpus():
    rows=json.loads((HERE/'edit-cases.json').read_bytes());gold=(HERE/'original-edit-vectors.bin').read_bytes();wire=bytearray(struct.pack('<I',len(rows)))
    for row in rows:
        raw=gold[row['offset']:row['offset']+row['bytes']];assert hashlib.sha256(raw).hexdigest()==row['sha256'];wire.extend(bytes.fromhex(row['input']))
    return bytes(wire),gold
class SizeEdit(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-size-edit-') as folder:
            native=ROOT/'driver_reimplementation/native';binary=Path(folder)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'twain_size_edit.c'),str(ROOT/'test_twain_size_edit.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual((r.returncode,r.stdout,r.stderr),(0,MESSAGE,b''))
            wire,gold=corpus();r=subprocess.run([str(binary),'--vectors'],input=wire,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr)
            if r.stdout!=gold:
                for i in range(len(gold)//64):
                    if r.stdout[64*i:64*i+64]!=gold[64*i:64*i+64]:self.fail(f'original edit mismatch at case{i}: input={wire[4+64*i:4+64*i+64].hex()} expected={gold[64*i:64*i+64].hex()} actual={r.stdout[64*i:64*i+64].hex()}')
            self.assertEqual(r.stdout,gold)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
