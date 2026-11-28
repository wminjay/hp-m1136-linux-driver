"""Color conversion, persistent error diffusion and acquired scan enlargement."""
from pathlib import Path
import ctypes as C,io,shutil,struct,subprocess,tempfile,unittest
from PIL import Image
ROOT=Path(__file__).resolve().parent
class Color(unittest.TestCase):
    def fixture(self,flags):
        with tempfile.TemporaryDirectory(prefix='m1136-scan-color-') as tmp:
            native=ROOT/'driver_reimplementation/native';binary=Path(tmp)/'test'
            args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(native),str(native/'twain_resample.c'),str(native/'twain_color.c'),str(ROOT/'test_twain_color.c'),'-o',str(binary)]
            r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode())
            r=subprocess.run([str(binary)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode())
            self.assertEqual(r.stdout,b'12 scan color and enlargement groups passed; synthetic pixels only\n');self.assertFalse(r.stderr)
    def test_optimized(self):self.fixture(['-O2'])
    def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
    def test_three_format_bitmap_roundtrip(self):
        class Page(C.Structure):
            _fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
        with tempfile.TemporaryDirectory(prefix='m1136-color-images-') as tmp:
            native=ROOT/'driver_reimplementation/native';library=Path(tmp)/'color.so'
            r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-I'+str(native),*[str(native/(n+'.c')) for n in ('twain_resample','twain_color','twain_dib')],'-o',str(library)],capture_output=True,timeout=45)
            self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(library))
            lib.tw_scan_enlarge.argtypes=[C.POINTER(Page),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
            lib.tw_scan_enlarge_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32)]
            lib.tw_scan_enlarge_output.argtypes=[C.c_uint32,C.c_uint32,C.c_uint16,C.POINTER(C.c_uint32),C.POINTER(C.c_uint32)]
            lib.tw_dib_size.argtypes=[C.POINTER(Page),C.POINTER(C.c_uint32)];lib.tw_dib_encode.argtypes=[C.POINTER(Page),C.c_void_p,C.c_uint32]
            for pixel in (0,1,2):
                for w,h in ((3,2),(5,4),(9,3)):
                    for factor in (2,4,16):
                        stride=4 if pixel==0 else w*(1 if pixel==1 else 3)+2
                        raw=bytes((x*73+y*37)&255 for y in range(h) for x in range(stride));source=C.create_string_buffer(raw)
                        page=Page(C.addressof(source),0,len(raw),w,h,stride,150,150,pixel);dw,dh=w*factor,h*factor
                        n=C.c_uint32();target_stride=C.c_uint32();work_size=C.c_uint32()
                        self.assertEqual(lib.tw_scan_enlarge_output(dw,dh,pixel,C.byref(target_stride),C.byref(n)),0)
                        self.assertEqual(lib.tw_scan_enlarge_workspace(w,dw,pixel,C.byref(work_size)),0)
                        output=(C.c_ubyte*n.value)();work=(C.c_float*((work_size.value+3)//4))()
                        self.assertEqual(lib.tw_scan_enlarge(C.byref(page),dw,dh,output,n.value,work,C.sizeof(work)),0)
                        image=Page(C.addressof(output),0,len(output),dw,dh,target_stride.value,150*factor,150*factor,pixel);dib_size=C.c_uint32()
                        self.assertEqual(lib.tw_dib_size(C.byref(image),C.byref(dib_size)),0);dib=(C.c_ubyte*dib_size.value)()
                        self.assertEqual(lib.tw_dib_encode(C.byref(image),dib,dib_size.value),0)
                        palette=8 if pixel==0 else 1024 if pixel==1 else 0
                        bmp=struct.pack('<2sIHHI',b'BM',14+len(dib),0,0,54+palette)+bytes(dib)
                        decoded=Image.open(io.BytesIO(bmp));decoded.load();self.assertEqual(decoded.size,(dw,dh))
                        if pixel==0:expected=bytes(255 if output[y*target_stride.value+x//8]&(128>>(x&7)) else 0 for y in range(dh) for x in range(dw))
                        else:expected=bytes(output)
                        self.assertEqual(decoded.convert('RGB' if pixel==2 else 'L').tobytes(),expected)
                        self.assertEqual(source.raw[:len(raw)],raw)
if __name__=='__main__':unittest.main()
