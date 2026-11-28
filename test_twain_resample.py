"""Golden acquired kernels and bounded synthetic buffer validation."""
from pathlib import Path
import ctypes as C,io,shutil,struct,subprocess,tempfile,unittest
from PIL import Image
ROOT=Path(__file__).resolve().parent
class Resample(unittest.TestCase):
    def fixture(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-cubic-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'twain_resample.c'),str(native/'twain_color.c'),str(ROOT/'test_twain_resample.c'),'-o',str(binary)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(binary)],capture_output=True,timeout=30)
            self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,b'10 cubic resample groups passed; synthetic pixels only\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.fixture(['-O2'])
    def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def test_scalar_and_RGB_bitmap_roundtrip(self):
        class Page(C.Structure):
            _fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
        with tempfile.TemporaryDirectory(prefix='m1136-cubic-images-') as tmp:
            native=ROOT/'driver_reimplementation/native';library=Path(tmp)/'kernel.so'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-I'+str(native),str(native/'twain_resample.c'),str(native/'twain_color.c'),str(native/'twain_dib.c'),'-o',str(library)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(library))
            lib.tw_cubic_enlarge8.argtypes=[C.POINTER(Page),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
            lib.tw_dib_size.argtypes=[C.POINTER(Page),C.POINTER(C.c_uint32)];lib.tw_dib_encode.argtypes=[C.POINTER(Page),C.c_void_p,C.c_uint32]
            for channels in (1,3):
                for w,h in ((1,1),(2,3),(5,4),(11,9)):
                    for factor in (2,4,16):
                        raw=bytes((x*73+y*37+c*109)&255 for y in range(h) for x in range(w) for c in range(channels));source=C.create_string_buffer(raw)
                        page=Page(C.addressof(source),0,len(raw),w,h,w*channels,150,150,1 if channels==1 else 2);dw,dh=w*factor,h*factor
                        output=(C.c_ubyte*(dw*dh*channels))();work=(C.c_float*(8*w*channels+16*dw*channels))()
                        self.assertEqual(lib.tw_cubic_enlarge8(C.byref(page),dw,dh,output,len(output),work,C.sizeof(work)),0)
                        image=Page(C.addressof(output),0,len(output),dw,dh,dw*channels,150*factor,150*factor,page.pixel_type);n=C.c_uint32()
                        self.assertEqual(lib.tw_dib_size(C.byref(image),C.byref(n)),0);dib=(C.c_ubyte*n.value)()
                        self.assertEqual(lib.tw_dib_encode(C.byref(image),dib,n.value),0)
                        offset=14+40+(1024 if channels==1 else 0);bmp=struct.pack('<2sIHHI',b'BM',14+n.value,0,0,offset)+bytes(dib)
                        decoded=Image.open(io.BytesIO(bmp));decoded.load();self.assertEqual(decoded.size,(dw,dh))
                        self.assertEqual(decoded.convert('L' if channels==1 else 'RGB').tobytes(),bytes(output))
                        self.assertEqual(source.raw[:len(raw)],raw)
if __name__=='__main__':unittest.main()
