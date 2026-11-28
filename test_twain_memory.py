"""Actual public MEMORY entry: padded rows, handles, cancellation and decoding."""
import ctypes as C
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from PIL import Image

ROOT=Path(__file__).resolve().parent
STEMS=('twain_core','twain_scan_settings','twain_dib','twain_file')

class Memory(unittest.TestCase):
    def build(self,directory,flags,name='test'):
        native=ROOT/'driver_reimplementation/native';binary=Path(directory)/name
        args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-I'+str(native),*flags,*[str(native/(s+'.c')) for s in STEMS],str(ROOT/'test_twain_memory.c'),'-o',str(binary)]
        r=subprocess.run(args,capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'));return binary
    def check(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-memory-') as td:
            binary=self.build(td,flags);r=subprocess.run([str(binary)],capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode(errors='replace'));self.assertEqual(r.stdout,b'18 MEMORY alignment, handle, progress, cancel and ownership groups passed; synthetic only\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.check(['-O2'])
    def test_sanitizers(self):self.check(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def test_independent_decoding(self):
        with tempfile.TemporaryDirectory(prefix='m1136-memory-decode-') as td:
            lib=C.CDLL(str(self.build(td,['-O2','-shared','-fPIC','-DTM_BRIDGE_ONLY'],'bridge.dylib')))
            lib.tm_begin.argtypes=[C.c_uint32]*5+[C.c_int32,C.c_uint32];lib.tm_step.argtypes=[C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32];lib.tm_step.restype=C.c_uint32;lib.tm_close.restype=C.c_uint32
            for pixel in range(4):
                for width in (1,3,7,8,9,17,257):
                    for handle in (False,True):
                        with self.subTest(pixel=pixel,width=width,handle=handle):
                            height=3;seed=29;used=(width+7)//8 if pixel==0 else width*(3 if pixel==2 else 1);stride=(used+3)&~3
                            self.assertEqual(lib.tm_begin(pixel,width,height,4 if pixel==0 else 5,seed,-1,0),0)
                            wire=(C.c_ubyte*(16384+86))();self.assertEqual(lib.tm_step(17 if handle else 9,16384,0,wire,len(wire)),len(wire));raw=bytes(wire);self.assertEqual(raw[:4],b'\6\0\0\0');payload=raw[70:70+stride*height]
                            for y in range(height):self.assertEqual(payload[y*stride+used:(y+1)*stride],bytes([0xe7 if pixel==0 else 0xa5])*(stride-used))
                            mode='1' if pixel==0 else 'RGB' if pixel==2 else 'L';image=Image.frombytes(mode,(width,height),payload,'raw',mode,stride,1)
                            if pixel==3:image=image.convert('RGB')
                            decoded=image.tobytes();expected=bytearray()
                            for y in range(height):
                                row=bytearray((x*37+y*19+seed)&255 for x in range(used))
                                if pixel==0 and width&7:row[-1]&=(255<<(8-(width&7)))&255
                                if pixel==3:expected.extend(v for v in row for _ in range(3))
                                else:expected.extend(row)
                            self.assertEqual(decoded,bytes(expected));self.assertEqual(lib.tm_close(),0)

if __name__=='__main__':unittest.main()
