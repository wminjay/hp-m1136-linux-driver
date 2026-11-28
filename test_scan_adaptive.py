"""Exact/adaptive/identity palette construction and independent output decoding."""
from pathlib import Path
import ctypes as C,io,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
class Result(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256),('match',C.c_uint32),('dither',C.c_uint32),('table',C.c_uint32*32768)]
class AdaptiveTests(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-adaptive-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),str(n/'scan_adaptive.c'),str(ROOT/'test_scan_adaptive.c'),'-o',str(out)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(out)],capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,b'18 adaptive palette, reservation and ownership groups passed; synthetic only\n')
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
 def test_quantizer_and_independent_png(self):
  from PIL import Image
  with tempfile.TemporaryDirectory(prefix='m1136-adaptive-images-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'lib.so';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(n/'scan_adaptive.c'),str(n/'scan_indexed.c'),'-o',str(out)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(out));lib.qa_palette_workspace.argtypes=[C.c_void_p];lib.qa_palette_build.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint32,C.c_uint16,C.c_uint16,C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];lib.ix_palette_nearest.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p];lib.ix_dither_size.argtypes=[C.c_uint32,C.c_void_p];lib.ix_dither_init_match.argtypes=[C.c_uint32,C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];lib.ix_dither_row.argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];images=0
   for maximum in (1,2,16,64,256):
    for w,h in ((3,2),(17,19)):
     data=bytes((x*31+y*79+c*53)&255 for y in range(h) for x in range(w) for c in range(3));inp=C.create_string_buffer(data);nbytes=C.c_uint32();self.assertEqual(lib.qa_palette_workspace(C.byref(nbytes)),0);work=(C.c_uint32*((nbytes.value+3)//4))();p=Result();self.assertEqual(lib.qa_palette_build(inp,len(data),w,h,w*3,maximum,0,None,C.byref(p),work,nbytes.value),0);size=C.c_uint32();self.assertEqual(lib.ix_dither_size(w,C.byref(size)),0);state=(C.c_ubyte*size.value)();self.assertEqual(lib.ix_dither_init_match(w,C.byref(p),p.table if p.match else None,state,len(state)),0);indices=bytearray()
     for y in range(h):
      if p.dither:
       line=C.create_string_buffer(data[y*w*3:(y+1)*w*3]);row=(C.c_ubyte*w)();self.assertEqual(lib.ix_dither_row(line,w,row,w,state,len(state)),0);indices.extend(row)
      else:
       for x in range(w):
        b,g,r=data[(y*w+x)*3:(y*w+x+1)*3];index=C.c_uint16();self.assertEqual(lib.ix_palette_nearest(C.byref(p),r,g,b,C.byref(index)),0);indices.append(index.value)
     image=Image.frombytes('P',(w,h),bytes(indices));image.putpalette(bytes(p.colors[i][c] for i in range(256) for c in (2,1,0)));b=io.BytesIO();image.save(b,format='PNG');decoded=Image.open(io.BytesIO(b.getvalue())).convert('RGB');self.assertEqual(decoded.size,(w,h));self.assertEqual(decoded.tobytes(),bytes(p.colors[i][c] for i in indices for c in (2,1,0)));self.assertEqual(inp.raw[:len(data)],data)
     if not p.dither:self.assertEqual(decoded.tobytes(),bytes(data[i+c] for i in range(0,len(data),3) for c in (2,1,0)))
     images+=1
   self.assertEqual(images,10)
if __name__=='__main__':unittest.main()
