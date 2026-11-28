"""Actual public event dispatch and native DSM loader with synthetic APIs."""
import ctypes as C
from pathlib import Path
import shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
STEMS=('twain_core','twain_scan_settings','twain_dib','twain_file','twain_events_win32')
class Events(unittest.TestCase):
    def build(self,td,flags,name='test'):
        n=ROOT/'driver_reimplementation/native';p=Path(td)/name
        r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-DSW_TEST_API','-I'+str(n),*flags,*[str(n/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_events.c'),'-o',str(p)],capture_output=True,timeout=60)
        self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'));return p
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-events-') as td:
            r=subprocess.run([str(self.build(td,flags))],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'));self.assertEqual(r.stdout,b'23 DSM notification, event routing, reentry and disable groups passed; synthetic only\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def test_full_event_buffers(self):
        with tempfile.TemporaryDirectory(prefix='m1136-events-buffer-') as td:
            lib=C.CDLL(str(self.build(td,['-O2','-shared','-fPIC','-DTE_BRIDGE_ONLY'],'events.dylib')));lib.te_reference.argtypes=[C.c_void_p,C.c_void_p]
            for state in (4,5,6,7):
                for message in (0x108a,0x8136,0x100):
                    for consumed in (0,1):
                        inp=(C.c_uint32*16)(0,state,29,message,0xa55a,99,65535,0,1,consumed,0,0,0,0,0x101,0);out=(C.c_uint32*25)();self.assertEqual(lib.te_reference(inp,out),0)
                        self.assertEqual(out[0],5 if message==0x108a or not consumed else 4);self.assertEqual(out[1],29);self.assertEqual(out[2],6 if message==0x108a else state);self.assertEqual(out[3],0 if consumed and message!=0x108a else 0xa55a);self.assertEqual(bytes(out)[68:],b'\xa5'*32)
if __name__=='__main__':unittest.main()
