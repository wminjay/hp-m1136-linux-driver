"""Contrast curve, signed level mapping, scalar rows and bitmap rendering."""
from pathlib import Path
import ctypes as C,io,math,shutil,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
class Contrast(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-contrast-') as d:
   n=ROOT/'driver_reimplementation/native';out=Path(d)/'test';args=[shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror',*flags,'-I'+str(n),str(n/'scan_contrast.c'),str(ROOT/'test_scan_contrast.c'),'-o',str(out)]
   r=subprocess.run(args,capture_output=True,timeout=45);self.assertEqual(r.returncode,0,r.stderr.decode());r=subprocess.run([str(out)],capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertEqual(r.stdout,b'9 scan contrast and scalar remap groups passed; synthetic data only\n');self.assertFalse(r.stderr)
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
 @classmethod
 def setUpClass(cls):
  cls.temporary=tempfile.TemporaryDirectory(prefix='m1136-contrast-api-');p=Path(cls.temporary.name)/'library.so'
  r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(ROOT/'driver_reimplementation/native/scan_contrast.c'),'-o',str(p)],capture_output=True,timeout=30)
  if r.returncode:raise RuntimeError(r.stderr.decode())
  cls.lib=C.CDLL(str(p));cls.lib.sc_contrast_table.argtypes=[C.c_int32,C.c_uint32,C.c_void_p,C.c_uint32];cls.lib.sc_signed_lut.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32]
  for n in ('sc_remap8','sc_remap16','sc_remap_palette4'):getattr(cls.lib,n).argtypes=[C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 @classmethod
 def tearDownClass(cls):cls.temporary.cleanup()
 def expected(self,c,n):
  if not c:return list(range(n))
  magnitude=abs(c);low=math.floor(magnitude*128/4000+0.5);cut=math.trunc(5.34*1.5**(math.log(magnitude*128/1000)/math.log(2)))
  high=max(low,256-cut);low*=n//256;high*=n//256
  if c<0:return [low+math.floor(i*(high-low)/n+0.5) for i in range(n)]
  return [0 if i<low else math.floor((i-low)*n/(high-low)+0.5) if i<high else n-1 for i in range(n)]
 def test_analytic_curve_and_signed_mapping(self):
  for n in (2,16,128,256,4096,65536):
   for c in (range(-1000,1001) if n==256 else (-1000,-999,-683,-500,-1,0,1,500,683,999,1000)):
    # MulDiv rounds ties upward; Python round is not its tie rule.
    wanted=self.expected(c,n);out=(C.c_uint32*n)();self.assertEqual(self.lib.sc_contrast_table(c,n,out,n),0);self.assertEqual(list(out),wanted,(n,c))
    self.assertEqual(self.lib.sc_signed_lut(out,n,n),0);signed=[(wanted[(i+n//2)%n]+n//2)%n for i in range(n)];self.assertEqual(list(out),signed,(n,c))
 def test_rendered_rgb_and_palette_rows(self):
  from PIL import Image
  width,height=17,9;source=bytes((x*53+y*79+c*101)%256 for y in range(height) for x in range(width) for c in range(3));inp=C.create_string_buffer(source)
  for contrast in (-1000,-683,-1,0,1,683,1000):
   table=(C.c_uint32*256)();self.assertEqual(self.lib.sc_contrast_table(contrast,256,table,256),0);out=(C.c_ubyte*len(source))();self.assertEqual(self.lib.sc_remap8(inp,len(source),table,256,out,len(out)),0)
   image=Image.frombytes('RGB',(width,height),bytes(out));stream=io.BytesIO();image.save(stream,format='BMP');stream.seek(0);decoded=Image.open(stream).convert('RGB');wanted=bytes(self.expected(contrast,256)[v] for v in source);self.assertEqual(decoded.tobytes(),wanted)
   # A palette consumer remaps RGB palette components, leaving indices intact.
   indices=bytes((x*7+y*29)%256 for y in range(height) for x in range(width));palette=bytes(v for i in range(256) for v in ((i*3)%256,255-i,i,(i*11)%256));mapped=(C.c_ubyte*1024)();self.assertEqual(self.lib.sc_remap_palette4(C.create_string_buffer(palette),256,table,0,mapped,1024),0);self.assertEqual(bytes(mapped)[3::4],palette[3::4])
   indexed=Image.frombytes('P',(width,height),indices);indexed.putpalette(bytes(mapped[4*i+c] for i in range(256) for c in (2,1,0)));stream=io.BytesIO();indexed.save(stream,format='BMP');stream.seek(0);decoded=Image.open(stream).convert('RGB');self.assertEqual(decoded.tobytes(),bytes(self.expected(contrast,256)[palette[i*4+c]] for i in indices for c in (2,1,0)))
if __name__=='__main__':unittest.main()
