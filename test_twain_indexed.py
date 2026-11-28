"""Indexed public metadata, all transfers and independent decoder evidence."""
from pathlib import Path
import ctypes as C,io,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Indexed(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-twain-indexed-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'test';args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),*[str(n/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp')],str(ROOT/'test_twain_indexed.c'),'-o',str(out)];r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(out)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,b'8 indexed TWAIN ownership, cache and transfer groups passed; synthetic only\n')
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
 def test_independent_indexed_decoding(self):
  from PIL import Image
  with tempfile.TemporaryDirectory(prefix='m1136-twain-indexed-codec-') as d:
   n=ROOT/'driver_reimplementation/native';path=Path(d)/'lib.so';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(n/'twain_dib.c'),str(n/'twain_bmp.c'),'-o',str(path)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(path));lib.tw_dib_palette_size.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p];lib.tw_dib_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];callback=C.CFUNCTYPE(C.c_uint16,C.c_void_p,C.c_void_p,C.c_uint32);lib.tw_bmp_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p,callback];images=0
   for count in (1,2,3,7,16,255,256):
    palette=Palette();palette.count=count
    for i in range(256):palette.colors[i][:]=[(i*23+32)&255,(i*7+33)&255,(i*11+34)&255,0xe7]
    for w,h in ((1,1),(3,2),(9,7),(17,3)):
     stride=w+3;indices=bytes((x*17+y*79)%count for y in range(h) for x in range(w));raw=b''.join(indices[y*w:(y+1)*w]+b'\xe7'*3 for y in range(h));source=C.create_string_buffer(raw);page=Page(C.addressof(source),None,len(raw),w,h,stride,150,150,3);before=bytes(palette);wanted=bytes(palette.colors[i][c] for i in indices for c in (2,1,0));size=C.c_uint32();self.assertEqual(lib.tw_dib_palette_size(C.byref(page),C.byref(palette),C.byref(size)),0);out=(C.c_ubyte*size.value)();self.assertEqual(lib.tw_dib_palette_encode(C.byref(page),C.byref(palette),out,len(out)),0);dib=bytes(out);self.assertEqual(int.from_bytes(dib[32:36],'little'),count);self.assertEqual(dib[43:40+count*4:4],bytes(count));image=Image.open(io.BytesIO(dib)).convert('RGB');self.assertEqual(image.tobytes(),wanted);self.assertEqual(image.size,(w,h));images+=1;chunks=[]
     @callback
     def write(_,p,n):chunks.append(C.string_at(p,n));return 0
     scratch=(C.c_ubyte*((w*3+3)&~3))();self.assertEqual(lib.tw_bmp_palette_encode(C.byref(page),C.byref(palette),scratch,len(scratch),None,write),0);image=Image.open(io.BytesIO(b''.join(chunks))).convert('RGB');self.assertEqual(image.tobytes(),wanted);self.assertEqual(image.size,(w,h));self.assertEqual(bytes(palette),before);self.assertEqual(source.raw[:len(raw)],raw);images+=1
   self.assertEqual(images,56)
if __name__=='__main__':unittest.main()
