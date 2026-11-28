"""Write-before-transfer and stored-file deletion policy; synthetic services."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=tuple('write-'+s for s in ('ok','invalid','get-fail','context-fail','false','dirty','null-item','null-context','release-fail','reentry'))+tuple('delete-'+s for s in ('ok','invalid','guid-fail','nonfile','get-fail','context-fail','false','dirty','null-item','null-context','release-fail','file-fail','notify-fail','null-name','reentry'))
class ItemActions(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-wia-actions-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DWA_TEST_API',*flags,'-I'+str(native),str(native/'wia_properties.c'),str(native/'wia_item_actions.c'),str(ROOT/'test_wia_item_actions.c'),'-o',str(binary)]
            r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            for case in CASES:
                with self.subTest(case=case):
                    r=subprocess.run([str(binary),case],capture_output=True,timeout=15);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,(case+' WIA item action passed; synthetic services only\n').encode());self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
