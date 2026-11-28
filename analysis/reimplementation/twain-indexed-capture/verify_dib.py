"""Execute original native DIB construction for variable index8 palettes.
Bitmap palette/rows have explicit storage and zero-padding fixtures; no OS.
"""
from pathlib import Path
import ctypes as C,hashlib,importlib.util,json,struct,subprocess
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('indexed_DIB_base',HERE.parent/'twain-palette-init/original_palette.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class Original(base.Palette):
 def __init__(self):super().__init__();self.allowed.extend([(0x1001f0f0,0x1001f0f0+976),(0x1001f520,0x1001f520+34)])
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,n*4))
  if a==0x10002770:self.mark('bitmap-access-storage-fixture');self.ret(1,4);return
  if a==0x1002a920:
   bitmap,start,count,out=args(4);assert not start and count==self.count and self.word(bitmap+0x14)==8;m.mem_write(out,self.palette);self.mark('palette-storage-fixture');self.ret(count,16);return
  if a==0x10046370:
   bitmap,out,row,n=args(4);assert self.word(bitmap+0x14)==8 and row<self.height and n==self.stride;m.mem_write(out,self.raster[row*n:(row+1)*n]);self.mark('zero-padded-bitmap-row-fixture');self.ret(n,16);return
  super().guard(m,a,size,_)
 def dib(self,indices,w,h,palette,dpi):
  self.count=len(palette)//4;self.palette=palette;self.height=h;self.stride=(w+3)&~3;self.raster=b''.join(indices[y*w:(y+1)*w]+bytes(self.stride-w) for y in range(h));self.cursor=0x20100000;self.allocations=set();m=self.mu;m.mem_write(0x10000000,self.image)
  for a,b in self.patches:m.mem_write(a,b)
  fields=[0]*42;fields[0]=168;fields[3:7]=[w,h,8,self.stride];fields[9]=1;fields[10]=self.count;fields[12]=1;fields[14]=len(self.raster);fields[18]=fields[19]=dpi;m.mem_write(0x20010000,struct.pack('<42I',*fields));stack=0x20078000;m.mem_write(stack,struct.pack('<3I',0x30000000,0x20010000,0));m.reg_write(X.UC_X86_REG_ESP,stack);m.emu_start(0x1001f520,0x30000000,timeout=5000000,count=2000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000;out=m.reg_read(X.UC_X86_REG_EAX);assert out in self.allocations and len(self.allocations)==1;return bytes(m.mem_read(out,40+4*self.count+len(self.raster)))
class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
class Palette(C.Structure):_fields_=[('count',C.c_uint32),('colors',(C.c_ubyte*4)*256)]
def main():
 path=HERE/'dib-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC',str(ROOT/'driver_reimplementation/native/twain_dib.c'),'-o',str(path)];r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('dib-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr;lib=C.CDLL(str(path));lib.tw_dib_palette_size.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p];lib.tw_dib_palette_encode.argtypes=[C.c_void_p,C.c_void_p,C.c_void_p,C.c_uint32];original=Original();cases=[];vectors=bytearray()
 for count in (1,2,3,7,16,127,255,256):
  pal=Palette();pal.count=count
  for i in range(count):pal.colors[i][:]=[(i*23+32)&255,(i*7+33)&255,(i*11+34)&255,0xe7]
  for w,h in ((1,1),(3,2),(9,7),(17,3)):
   for dpi in (150,19200):
    indices=bytes((x*17+y*79)%count for y in range(h) for x in range(w));expected=original.dib(indices,w,h,bytes(pal)[4:4+4*count],dpi);data=b''.join(indices[y*w:(y+1)*w]+b'\xe7\xe7' for y in range(h));source=C.create_string_buffer(data);page=Page(C.addressof(source),None,len(data),w,h,w+2,dpi,dpi,3);size=C.c_uint32();assert not lib.tw_dib_palette_size(C.byref(page),C.byref(pal),C.byref(size)) and size.value==len(expected);out=(C.c_ubyte*size.value)();assert not lib.tw_dib_palette_encode(C.byref(page),C.byref(pal),out,len(out)) and bytes(out)==expected and source.raw[:len(data)]==data;cases.append(dict(count=count,width=w,height=h,dpi=dpi,indices=indices.hex(),palette=bytes(pal)[4:4+4*count].hex(),offset=len(vectors),bytes=len(expected),sha256=hashlib.sha256(expected).hexdigest()));vectors.extend(expected)
 (HERE/'dib-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-dib-vectors.bin').write_bytes(vectors);result=dict(result='PASS-original-variable-index8-DIB-construction-with-zero-padded-row-storage',cases=len(cases),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),fixtures=original.stats,actual_DIB_count_header_palette_reserved_and_rows_executed=True,original_Cplusplus_bitmap_and_OS_not_executed=True,Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'dib-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
