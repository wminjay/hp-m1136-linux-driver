"""Independent preview fit, four-format processing and PNG round trips."""
from pathlib import Path
import ctypes as C,hashlib,io,json,shutil,struct,subprocess,tempfile,unittest
ROOT=Path(__file__).resolve().parent
SOURCES=('twain_preview.c','scan_shrink.c','scan_indexed_frame.c','scan_adaptive.c','scan_indexed.c','twain_resample.c','twain_color.c')
def zoom_corpus():
 here=ROOT/'analysis/reimplementation/twain-preview-sharpen';rows=json.loads((here/'zoom-cases.json').read_bytes());wire=(here/'original-zoom-vectors.bin').read_bytes();data=bytearray(struct.pack('<II',0x314d5a50,len(rows)))
 for r in rows:
  raw=wire[r['offset']:r['offset']+r['bytes']];assert hashlib.sha256(raw).hexdigest()==r['sha256'];data.extend(struct.pack('<4I',*r['shape']))
 return bytes(data),wire
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
class Layout(C.Structure):_fields_=[(n,C.c_uint32) for n in ('width','height','stride','bytes','workspace')]
class PreviewTests(unittest.TestCase):
 def fixture(self,flags):
  with tempfile.TemporaryDirectory(prefix='m1136-preview-') as d:
   n=ROOT/'driver_reimplementation/native';binary=Path(d)/'test';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off',*flags,'-I'+str(n),*[str(n/s) for s in SOURCES],str(ROOT/'test_scan_preview.c'),'-o',str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);r=subprocess.run([str(binary)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,b'18 preview fit, shrink, preparation and ownership groups passed; synthetic only\n')
   data,wanted=zoom_corpus();r=subprocess.run([str(binary),'--zoom'],input=data,capture_output=True,timeout=30);self.assertEqual(r.returncode,0,r.stderr.decode());self.assertFalse(r.stderr);self.assertEqual(r.stdout,wanted)
 def test_optimized(self):self.fixture(['-O2'])
 def test_sanitizers(self):self.fixture(['-O1','-fsanitize=address,undefined','-fno-omit-frame-pointer'])
 def test_png_round_trips(self):
  from PIL import Image
  with tempfile.TemporaryDirectory(prefix='m1136-preview-images-') as d:
   n=ROOT/'driver_reimplementation/native';library=Path(d)/'preview.so';r=subprocess.run([shutil.which('cc'),'-std=c11','-Wall','-Wextra','-Werror','-ffp-contract=off','-O2','-shared','-fPIC',*[str(n/s) for s in SOURCES],'-o',str(library)],capture_output=True,timeout=60);self.assertEqual(r.returncode,0,r.stderr.decode());lib=C.CDLL(str(library));lib.tp_plan.argtypes=[C.c_uint32]*4+[C.c_uint16,C.POINTER(Layout)];lib.tp_prepare.argtypes=[C.POINTER(Page),C.POINTER(Palette),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32];images=0
   for pixel in range(4):
    for sw,sh in ((7,9),(13,17),(33,31)):
     line=(sw+7)//8 if pixel==0 else sw*(3 if pixel==2 else 1);stride=((line+3)&~3) if pixel==0 else line+5;raw=bytes((i*79+31)&255 for i in range(stride*sh));source=C.create_string_buffer(raw);page=Page(C.addressof(source),None,len(raw),sw,sh,stride,150,150,pixel);palette=Palette();palette.count=256
     for i in range(256):palette.colors[i][:]=[i,(i*73)&255,(i*17)&255,0]
     before=bytes(palette)
     for cw,ch in ((2,2),(7,19),(sw,sh),(41,53)):
      plan=Layout();self.assertEqual(lib.tp_plan(sw,sh,cw,ch,pixel,C.byref(plan)),0);out=(C.c_ubyte*plan.bytes)();work=(C.c_uint32*((plan.workspace+3)//4))();self.assertEqual(lib.tp_prepare(C.byref(page),C.byref(palette),cw,ch,out,plan.bytes,work,C.sizeof(work)),0);w,h=plan.width,plan.height;n=(w+7)//8 if pixel==0 else plan.stride;packed=b''.join(bytes(out)[y*plan.stride:y*plan.stride+n] for y in range(h))
      if pixel==0:
       image=Image.frombytes('1',(w,h),packed);expected=bytes(255 if packed[y*n+x//8]&(128>>(x&7)) else 0 for y in range(h) for x in range(w));converted='L'
      elif pixel==1:image=Image.frombytes('L',(w,h),packed);expected=packed;converted='L'
      elif pixel==2:image=Image.frombytes('RGB',(w,h),packed);expected=packed;converted='RGB'
      else:image=Image.frombytes('P',(w,h),packed);image.putpalette(bytes(palette.colors[i][c] for i in range(256) for c in (2,1,0)));expected=bytes(palette.colors[i][c] for i in packed for c in (2,1,0));converted='RGB'
      wire=io.BytesIO();image.save(wire,format='PNG');decoded=Image.open(io.BytesIO(wire.getvalue())).convert(converted);self.assertEqual(decoded.size,(w,h));self.assertEqual(decoded.tobytes(),expected);self.assertEqual(source.raw[:len(raw)],raw);self.assertEqual(bytes(palette),before);images+=1
   self.assertEqual(images,48)
if __name__=='__main__':unittest.main()
