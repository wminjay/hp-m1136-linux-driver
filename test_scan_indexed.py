"""Indexed palette matching/error diffusion and independent PNG decoding."""
from pathlib import Path
import ctypes as C,io,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class IndexedTests(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-indexed-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),str(n/'scan_indexed.c'),str(ROOT/'test_scan_indexed.c'),'-o',str(out)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(out)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,b'22 indexed palette, cache and mode1 ownership cases passed; synthetic only\n')
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
 def test_independent_png_decoding(self):
  from PIL import Image
  with tempfile.TemporaryDirectory(prefix='m1136-indexed-png-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'lib.so';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(n/'scan_indexed.c'),'-o',str(out)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(out));lib.ix_palette_fixed.argtypes=[C.c_uint16,C.c_void_p];lib.ix_palette_web.argtypes=[C.c_void_p];lib.ix_dither_size.argtypes=[C.c_uint32,C.c_void_p];lib.ix_dither_init.argtypes=[C.c_uint32,C.c_void_p,C.c_void_p,C.c_uint32];lib.ix_dither_row.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
   images=0
   for kind in ('fixed','web','custom'):
    for w,h in ((1,7),(3,2),(17,11),(67,5)):
     p=Palette()
     if kind=='fixed':self.assertEqual(lib.ix_palette_fixed(8,C.byref(p)),0)
     elif kind=='web':self.assertEqual(lib.ix_palette_web(C.byref(p)),0)
     else:
      p.count=256
      for i in range(256):p.colors[i][:]=[(i*37)&255,(i*71)&255,(i*113)&255,0]
     size=C.c_uint32();self.assertEqual(lib.ix_dither_size(w,C.byref(size)),0);state=(C.c_ubyte*size.value)();self.assertEqual(lib.ix_dither_init(w,C.byref(p),state,len(state)),0);indices=bytearray()
     for y in range(h):
      raw=bytes((x*31+y*79+c*53)&255 for x in range(w) for c in range(3));line=C.create_string_buffer(raw);row=(C.c_ubyte*w)();self.assertEqual(lib.ix_dither_row(line,w,row,w,state,len(state)),0);indices.extend(row);self.assertEqual(line.raw[:len(raw)],raw)
     image=Image.frombytes('P',(w,h),bytes(indices));image.putpalette(bytes(p.colors[i][c] for i in range(256) for c in (2,1,0)));stream=io.BytesIO();image.save(stream,format='PNG');decoded=Image.open(io.BytesIO(stream.getvalue())).convert('RGB');self.assertEqual(decoded.size,(w,h));self.assertEqual(decoded.tobytes(),bytes(p.colors[i][c] for i in indices for c in (2,1,0)));images+=1
   self.assertEqual(images,12)
if __name__=='__main__':unittest.main()
