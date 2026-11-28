"""Acquired contrast/interval/signed-LUT CPU reference, no OS PE loader.
Original contrast control and LUT interval/signed conversion run. Allocator,
remap sink, Win32 MulDiv and CRT transcendental/truncation are fixtures.
The CRT fixture uses a 100-digit curve and its integer distance is recorded;
this does not prove original CRT/FPU behavior or whole bitmap processing.
"""
from pathlib import Path
import ctypes as C,hashlib,importlib.util,json,math,struct,subprocess,time
import mpmath as mp,pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Original:
 def __init__(self):
  self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);self.pins=[]
  for name,base in [('ltimgclr15u.dll',0x10000000),('Ltimgutl15u.dll',0x11000000)]:
   p=ROOT/'extracted/support'/name;raw=p.read_bytes();pe=pefile.PE(data=raw);size=(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095;im=pe.get_memory_mapped_image(ImageBase=base);m.mem_map(base,size);m.mem_write(base,im);self.pins.append(dict(path=str(p.relative_to(ROOT)),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
  m.mem_map(0x20000000,0x400000);m.mem_map(0x30000000,0x1000)
  m.mem_write(0x1002d000,struct.pack('<I',0x30000200));m.mem_write(0x11017010,struct.pack('<I',0x30000200))
  m.mem_write(0x30000300,b'\xdd\x05'+struct.pack('<I',0x30000f00)+b'\xc3');m.mem_write(0x30000310,b'\xdd\xd8\xc3')
  self.outside=[];self.math={};self.stats={};self.allocated=False;self.cursor=0x20080000;self.alloc={};self.tables=0;m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def ret(self,value=1,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);ret=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,ret)
 def mark(self,n):self.stats[n]=self.stats.get(n,0)+1
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
  if a==0x30000200:
   number,numerator,denominator=args(3);assert denominator and max(number,numerator,denominator)<=65536
   self.ret((number*numerator+denominator//2)//denominator,12);self.mark('Win32-MulDiv-fixture')
  elif a==0x1002c35c:
   bitmap,table,count=args(3);assert bitmap==0x20010000 and not self.allocated
   m.mem_write(table,struct.pack('<I',0x20020000));m.mem_write(count,struct.pack('<I',self.n));m.mem_write(0x20020000,bytes([0xa5])*(self.n*4));self.allocated=True;self.ret(1,12);self.mark('table-allocation-size-fixture')
  elif a in (0x1002c362,0x1002c3b0):m.reg_write(X.UC_X86_REG_EIP,0x1100ea20 if a==0x1002c362 else 0x1100d6b0)
  elif a==0x1001d710:
   raw=bytes(m.mem_read(sp+4,8));value=struct.unpack('<d',raw)[0]
   if raw not in self.math:self.math[raw]=float(mp.mpf(self.coefficient)*mp.power(mp.mpf('1.5'),mp.log(mp.mpf(value))/mp.log(2)))
   self.last_math=self.math[raw];m.mem_write(0x30000f00,struct.pack('<d',self.last_math));m.reg_write(X.UC_X86_REG_EIP,0x30000300);self.mark('100-digit-transcendental-fixture')
  elif a==0x1002c3d0:
   m.reg_write(X.UC_X86_REG_EAX,int(self.last_math));m.reg_write(X.UC_X86_REG_EDX,0);m.reg_write(X.UC_X86_REG_EIP,0x30000310);self.mark('nonnegative-truncation-fixture')
  elif a==0x1002c356:
   bitmap,table,count,flags,start,end=args(6);assert (bitmap,table,count,flags,start,end)==(0x20010000,0x20020000,self.n,0,0,100)
   self.output=bytes(m.mem_read(table,count*4));self.ret(1,24);self.mark('bitmap-remap-sink-fixture')
  elif a==0x1002c1ac:
   p,line,file=args(3);assert p==0x20020000 and self.allocated;self.allocated=False;self.ret(1,12);self.mark('table-free-fixture')
  elif a==0x1002c308:
   self.ret();self.mark('NoProcessingNeeded-fixture')
  elif a==0x11016542:
   count,unit,line,file=args(4);assert unit==4 and count==self.n;address=self.cursor;self.cursor+=(count*4+15)&~15;assert self.cursor<0x203f0000;self.alloc[address]=count*4;self.ret(address,16);self.mark('signed-temp-allocation-fixture')
  elif a==0x1101657e:
   dst,src,n=args(3);assert n==self.n*4;m.mem_write(dst,bytes(m.mem_read(src,n)));self.ret(dst,12);self.mark('signed-memory-copy-fixture')
  elif a==0x1101653c:
   address,line,file=args(3);assert address in self.alloc;self.alloc.pop(address);self.ret(1,12);self.mark('signed-temp-free-fixture')
  elif not (0x1001d750<=a<0x1001d8eb or 0x1100ea20<=a<0x1100eab0 or 0x1100d6b0<=a<0x1100d745 or 0x30000300<=a<0x30000307 or 0x30000310<=a<0x30000313):
   self.outside.append(hex(a));m.emu_stop()
 def table(self,value,n,signed=0,cw=0x27f):
  self.n=n;self.outside=[];self.cursor=0x20080000;self.output=None;m=self.mu;self.coefficient=struct.unpack('<d',bytes(m.mem_read(0x1002d880,8)))[0]
  m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.reg_write(X.UC_X86_REG_FPCW,cw);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff)
  bitmap=[0]*42;bitmap[0]=168;bitmap[5]=8;bitmap[9]=0x200 if signed else 0;m.mem_write(0x20010000,struct.pack('<42I',*bitmap));m.mem_write(0x20008000,struct.pack('<III',0x30000000,0x20010000,value&0xffffffff))
  m.emu_start(0x1001d750,0x30000000,timeout=60000000,count=50000000);assert not self.outside and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.outside,hex(m.reg_read(X.UC_X86_REG_EIP)))
  assert m.reg_read(X.UC_X86_REG_EAX)==1 and not self.alloc and not self.allocated
  if not value:
   assert self.output is None
   self.output=struct.pack('<'+'I'*n,*range(n)) # semantic no-op; original allocates no table
  self.tables+=1;return self.output

def main():
 mp.mp.dps=100;begin=time.monotonic();native=ROOT/'driver_reimplementation/native';library=HERE/'contrast-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared',str(native/'scan_contrast.c'),'-o',str(library)];r=subprocess.run(args,capture_output=True,timeout=30)
 for name in ('stdout','stderr'):(HERE/('reference-compile.'+name)).write_bytes(getattr(r,name))
 assert not r.returncode,r.stderr
 lib=C.CDLL(str(library));lib.sc_contrast_table.argtypes=[C.c_int32,C.c_uint32,C.c_void_p,C.c_uint32];lib.sc_signed_lut.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32]
 original=Original();cases=[];vectors=bytearray();unsigned=0;signed_count=0
 configs=[(c,256,0,0x27f) for c in range(-1000,1001)]
 configs += [(c,n,signed,cw) for n in (2,16,128,512,4096,65536) for c in (-1000,-683,-1,0,1,683,1000) for signed in (0,1) for cw in (0x27f,0x37f)]
 for c,n,signed,cw in configs:
  raw=original.table(c,n,signed,cw);out=(C.c_uint32*n)();assert not lib.sc_contrast_table(c,n,out,n)
  if signed:assert not lib.sc_signed_lut(out,n,n)
  got=bytes(out);assert got==raw,(c,n,signed,hex(cw),next((i for i,(a,b) in enumerate(zip(got,raw)) if a!=b),None))
  cases.append(dict(contrast=c,entries=n,signed=signed,control_word=hex(cw),bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),offset=len(vectors),zero_contrast_noop_fixture=c==0));vectors.extend(raw)
  signed_count+=signed;unsigned+=not signed
 (HERE/'lut-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-luts.bin').write_bytes(vectors);(HERE/'original-sources.json').write_text(json.dumps(original.pins,indent=2)+'\n')
 result=dict(result='PASS-acquired-contrast-and-signed-LUT-control-with-explicit-CRT-fixtures',tables=len(cases),unsigned_tables=unsigned,signed_tables=signed_count,bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),seconds=time.monotonic()-begin,substitutions=original.stats,transcendental_fixture=True,original_CRT_math_executed=False,original_bitmap_remap_executed=False,Windows_execution=False,USB=False,driver_complete=False)
 (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
