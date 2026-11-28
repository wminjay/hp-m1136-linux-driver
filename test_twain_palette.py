"""Source-owned display palettes and independently decoded DIB/BMP output."""
from pathlib import Path
import ctypes as C,io,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class PaletteTests(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-palette-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'test';args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),*[str(n/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_bmp')],str(ROOT/'test_twain_palette.c'),'-o',str(out)]
   r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(out)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,b'12 TWAIN palette ownership and transfer cases passed; synthetic only\n');self.assertFalse(r.stderr)
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
 def test_independent_palette_decoding(self):
  from PIL import Image
  with tempfile.TemporaryDirectory(prefix='m1136-palette-codec-') as d:
   n=ROOT/'driver_reimplementation/native';p=Path(d)/'lib.so';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(n/'twain_dib.c'),str(n/'twain_bmp.c'),'-o',str(p)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(p));lib.tw_dib_palette_size.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p];lib.tw_dib_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];callback=C.CFUNCTYPE(C.c_uint16,C.c_void_p,C.c_void_p,C.c_uint32);lib.tw_bmp_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32,C.c_void_p,callback]
   images=0
   for pixel in (0,1):
    for w,h in ((1,1),(3,2),(9,7),(17,3)):
     stride=((w+7)//8+3)&~3 if pixel==0 else w+3
     indices=[((x*7+y*11)&1) if pixel==0 else ((x*17+y*79)&255) for y in range(h) for x in range(w)]
     data=bytearray([0xe7]*(stride*h))
     for y in range(h):
      if pixel==0:
       for x in range((w+7)//8):data[y*stride+x]=0
       for x in range(w):data[y*stride+x//8]|=indices[y*w+x]<<(7-x%8)
      else:data[y*stride:y*stride+w]=bytes(indices[y*w:(y+1)*w])
     source=C.create_string_buffer(bytes(data));page=Page(C.addressof(source),0,len(data),w,h,stride,150,150,pixel)
     for colors in ('dark','light','colored'):
      palette=Palette();palette.count=2 if pixel==0 else 256
      for i in range(palette.count):
       level=255*i if pixel==0 else i
       values=(32+level*132//255,)*3 if colors=='dark' else (128+level*127//255,)*3 if colors=='light' else (level,255-level,(level*3)&255)
       for c in range(3):palette.colors[i][c]=values[c]
       palette.colors[i][3]=(i*11+7)&255
      wanted=bytes(palette.colors[index][c] for index in indices for c in (2,1,0));size=C.c_uint32();self.assertEqual(lib.tw_dib_palette_size(C.byref(page),C.byref(palette),C.byref(size)),0);out=(C.c_ubyte*size.value)();self.assertEqual(lib.tw_dib_palette_encode(C.byref(page),C.byref(palette),out,size.value),0);dib=bytes(out);self.assertEqual(dib[40:40+palette.count*4],bytes(palette)[4:4+palette.count*4]);decoded=Image.open(io.BytesIO(dib)).convert('RGB');self.assertEqual(decoded.size,(w,h));self.assertEqual(decoded.tobytes(),wanted);images+=1
      chunks=[]
      @callback
      def write(_,p,n):chunks.append(C.string_at(p,n));return 0
      scratch=(C.c_ubyte*((w*3+3)&~3))();self.assertEqual(lib.tw_bmp_palette_encode(C.byref(page),C.byref(palette),scratch,len(scratch),None,write),0);bmp=b''.join(chunks);decoded=Image.open(io.BytesIO(bmp)).convert('RGB');self.assertEqual(decoded.tobytes(),wanted);self.assertEqual(decoded.size,(w,h));images+=1
      self.assertEqual(source.raw[:len(data)],bytes(data))
   self.assertEqual(images,48)
if __name__=='__main__':unittest.main()
