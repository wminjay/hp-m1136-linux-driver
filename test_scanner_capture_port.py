"""Actual native transport/protocol runner using synthetic Win32 APIs."""
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
CASES=('gray','rgb','large-read','invalid','short-get','short-set','missing-row','pending','abort','trailing','pixel-budget','wrong-width','cancel-before','cancel-get','cancel-set','cancel-start','callback-error','late-cancel','late-error','reset-before-write','repeat',*[f'alloc-{i}' for i in range(1,6)],*[f'free-{i}' for i in range(1,6)])
class Port(unittest.TestCase):
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-scan-port-') as tmp:
            native=ROOT/'driver_reimplementation/native';base=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DSW_TEST_API','-I'+str(native),*flags]
            for label,stems,test,cases in [('transport',('scanner_usb_win32',),'test_scanner_borrow_win32.c',(None,)),('capture',('scanner_usb_win32','scanner_acquire','scanner_capture_port_win32'),'test_scanner_capture_port.c',CASES)]:
                binary=Path(tmp)/label;r=subprocess.run([*base,*[str(native/(stem+'.c')) for stem in stems],str(ROOT/test),'-o',str(binary)],capture_output=True,timeout=45)
                self.assertEqual(r.returncode,0,r.stderr.decode())
                for case in cases:
                    with self.subTest(profile=label,case=case):
                        r=subprocess.run([str(binary),*([case] if case else [])],capture_output=True,timeout=30)
                        self.assertEqual(r.returncode,0,r.stderr.decode())
                        expected=(case+' existing-port capture passed; synthetic API only\n').encode() if case else b'16 Win32 scanner groups passed; synthetic API only\n3 borrowed scanner transport groups passed; synthetic API only\n'
                        self.assertEqual(r.stdout,expected);self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_asan_ubsan(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
if __name__=='__main__':unittest.main()
