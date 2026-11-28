"""Full-frame indexed conversion/enlargement and independent PNG decoding."""
from pathlib import Path
import ctypes as C,io,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
SOURCES=('scan_indexed_frame.c','scan_adaptive.c','scan_indexed.c','twain_resample.c','twain_color.c')
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class IndexedFrameTests(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-indexed-frame-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(n),*[str(n/s) for s in SOURCES],str(ROOT/'test_scan_indexed_frame.c'),'-o',str(out)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(out)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,b'14 indexed frame conversion, palette enlargement and ownership groups passed; synthetic only\n')
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
 def test_png_conversion_and_enlargement(self):
  from PIL import Image
  with tempfile.TemporaryDirectory(prefix='m1136-indexed-frame-images-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'lib.so';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-fPIC',*[str(n/s) for s in SOURCES],'-o',str(out)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(out));lib.si_convert_workspace.argtypes=[C.c_uint32,C.c_void_p];lib.si_convert.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32];lib.si_enlarge_workspace.argtypes=[C.c_uint32,C.c_uint32,C.c_void_p];lib.si_enlarge.argtypes=[C.c_void_p,C.c_void_p,C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];images=0
   def decode(indices,palette,w,h):
    nonlocal images
    image=Image.frombytes('P',(w,h),indices);image.putpalette(bytes(palette.colors[i][c] for i in range(256) for c in (2,1,0)));wire=io.BytesIO();image.save(wire,format='PNG');got=Image.open(io.BytesIO(wire.getvalue())).convert('RGB');self.assertEqual(got.size,(w,h));self.assertEqual(got.tobytes(),bytes(palette.colors[i][c] for i in indices for c in (2,1,0)));images+=1;return got.tobytes()
   for selector in (0,1002,1004,1005):
    for w,h in ((3,2),(17,19)):
     raw=bytes((x*31+y*79+c*53)&255 for y in range(h) for x in range(w) for c in range(3));source=C.create_string_buffer(raw);size=C.c_uint32();self.assertEqual(lib.si_convert_workspace(w,C.byref(size)),0);work=(C.c_uint32*((size.value+3)//4))();palette=Palette();indices=(C.c_ubyte*(w*h))();self.assertEqual(lib.si_convert(source,len(raw),w,h,w*3,selector,None,indices,len(indices),C.byref(palette),work,C.sizeof(work)),0);before=bytes(palette);decoded=decode(bytes(indices),palette,w,h)
     if selector==1004 and w*h<=256:self.assertEqual(decoded,bytes(raw[i+c] for i in range(0,len(raw),3) for c in (2,1,0)))
     dw,dh=4*w,2*h;page=Page(C.addressof(indices),None,len(indices),w,h,w,150,150,3);self.assertEqual(lib.si_enlarge_workspace(w,dw,C.byref(size)),0);work=(C.c_uint32*((size.value+3)//4))();result=(C.c_ubyte*(dw*dh))();self.assertEqual(lib.si_enlarge(C.byref(page),C.byref(palette),dw,dh,result,len(result),work,C.sizeof(work)),0);decode(bytes(result),palette,dw,dh);self.assertEqual(bytes(palette),before);self.assertEqual(source.raw[:len(raw)],raw)
   self.assertEqual(images,16)
if __name__=='__main__':unittest.main()
