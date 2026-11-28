"""Differential acquired spline/vertical math and RGB image enlargement.
No OS PE loading. Original allocators/bitmap row storage are substituted;
RGB24 identity-format conversion is asserted, never used for Gray/BW claims.
"""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
import pefile,unicorn
from unicorn import x86_const as X
from probe_kernel import Kernel,HERE,ROOT
class Reference(Kernel):
 def __init__(self):
  super().__init__();self.copies=0;self.allocator={};self.cursor=0x20200000;self.source=b'';self.output=bytearray();self.bitmap_rows=0;self.conversions=0
  p=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'));self.imports={}
  for g in p.DIRECTORY_ENTRY_IMPORT:
   for i in g.imports:
    if i.name in (b'malloc',b'free'):
     a=0x30000100+len(self.imports)*16;self.imports[a]=i.name;self.mu.mem_write(i.address,struct.pack('<I',a))
  assert set(self.imports.values())=={b'malloc',b'free'}
 def ret(self,value=1,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);ret=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,ret)
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
  if a==0x1005ea92:
   dst,src,n=args(3);assert n<200000;m.mem_write(dst,bytes(m.mem_read(src,n)));self.copies+=1;self.ret(dst)
  elif a in self.imports:
   value=args(1)[0]
   if self.imports[a]==b'malloc':
    assert 0<value<200000;address=self.cursor;self.cursor+=(value+15)&~15;assert self.cursor<0x203f0000;self.allocator[address]=value;m.mem_write(address,bytes([0xa5])*value);self.ret(address)
   else:assert value in self.allocator;self.allocator.pop(value);self.ret()
  elif a in (0x10002b90,0x10002bc0):self.ret(1,4 if a==0x10002b90 else 8)
  elif a==0x10051d60:
   target=args(1)[0];m.mem_write(target,bytes(4));self.ret(0,4)
  elif a in (0x10046370,0x10046960):
   bitmap,buffer,y,n=args(4)
   if a==0x10046370:
    assert bitmap==0x20010000 and y<self.sh and n==self.ss;m.mem_write(buffer,self.source[y*self.ss:(y+1)*self.ss])
   else:
    assert bitmap==0x20011000 and y<self.dh and n==self.ds;self.output[y*self.ds:(y+1)*self.ds]=m.mem_read(buffer,n)
   self.bitmap_rows+=1;self.ret(n,16)
  elif a==0x1001d150:
   buffer,width,oldbits,newbits,oldorder,neworder,oldpal,newpal,flags,start,end=args(11)
   assert oldbits==newbits==24 and oldorder==neworder==1 and width in (self.sw,self.dw) and start==0 and end==7
   self.conversions+=1;self.ret(1,44)
  elif a==0x1002b650:self.ret(1) # final region/bitmap bookkeeping, no output math
  else:super().guard(m,a,size,_)
 def derivatives(self,previous,current,next,after):
  n=len(current);m=self.mu
  for a,raw in zip((0x20010000,0x20020000,0x20030000,0x20040000),(previous,current,next,after)):m.mem_write(a,raw)
  self.run(0x100395d0,[n,0x20010000,0x20040000,0x20060000],[(X.UC_X86_REG_ECX,0x20050000),(X.UC_X86_REG_EDX,0x20020000),(X.UC_X86_REG_EAX,0x20030000)])
  return bytes(m.mem_read(0x20050000,n*4)),bytes(m.mem_read(0x20060000,n*4))
 def evaluate(self,current,next,fraction):
  n=len(current);raw=struct.unpack('<I',struct.pack('<f',fraction))[0];self.mu.mem_write(0x20020000,current);self.mu.mem_write(0x20030000,next)
  self.run(0x100398c0,[0x20070000,raw,0x20050000,0x20060000],[(X.UC_X86_REG_ECX,0x20020000),(X.UC_X86_REG_EDX,n),(X.UC_X86_REG_EAX,0x20030000)])
  return bytes(self.mu.mem_read(0x20070000,n))
 def frame(self,pixels,sw,sh,dw,dh):
  self.sw,self.sh,self.dw,self.dh=sw,sh,dw,dh;self.ss=(3*sw+3)&~3;self.ds=(3*dw+3)&~3
  self.source=b''.join(pixels[y*sw*3:(y+1)*sw*3]+bytes([0xe7])*(self.ss-3*sw) for y in range(sh));self.output=bytearray([0xa5]*(self.ds*dh));self.cursor=0x20200000;self.allocator={}
  for address,w,h,stride in ((0x20010000,sw,sh,self.ss),(0x20011000,dw,dh,self.ds)):
   fields=[0]*42;fields[0]=0xa8;fields[3:7]=[w,h,24,stride];fields[9]=1;fields[13]=1;fields[14]=stride*h;fields[18]=fields[19]=150;fields[27]=fields[34]=7;fields[35]=100;self.mu.mem_write(address,struct.pack('<42I',*fields))
  self.run(0x10036590,[0x20010000,0x20011000,0xa8],[])
  assert self.mu.reg_read(X.UC_X86_REG_EAX)==1 and not self.allocator
  return b''.join(self.output[y*self.ds:y*self.ds+dw*3] for y in range(dh))
def main():
 start=time.monotonic();native=ROOT/'driver_reimplementation/native';path=HERE/'resample-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-ffp-contract=off','-shared','-I'+str(native),str(native/'twain_resample.c'),'-o',str(path)];r=subprocess.run(args,capture_output=True)
 for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode,r.stderr
 lib=C.CDLL(str(path));lib.tw_cubic_row8.argtypes=[C.c_void_p,C.c_uint32,C.c_uint32,C.c_uint16,C.c_void_p,C.c_void_p,C.c_void_p];lib.tw_cubic_vertical8.argtypes=[C.c_void_p]*4+[C.c_uint32,C.c_float,C.c_void_p,C.c_void_p,C.c_void_p]
 class Page(C.Structure):_fields_=[('data',C.c_void_p),('lease',C.c_void_p),('bytes',C.c_uint32),('width',C.c_uint32),('height',C.c_uint32),('stride',C.c_uint32),('x_dpi',C.c_uint32),('y_dpi',C.c_uint32),('pixel_type',C.c_uint16)]
 lib.tw_cubic_enlarge8.argtypes=[C.POINTER(Page),C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32,C.c_void_p,C.c_uint32]
 original=Reference();rng=random.Random(0x1136c0b);counts=dict(rows=0,row_pixels=0,row_coefficient_values=0,vertical_cases=0,vertical_pixels=0,RGB_frames=0,RGB_pixels=0);row_vectors=bytearray();frame_vectors=bytearray();cases=[]
 for width in range(1,34):
  for channels in (1,3):
   for new in sorted({width,width+1,width*2,width*3,width*4,width*16}):
    raw=bytes(rng.randrange(256) for _ in range(width*channels));buffer=C.create_string_buffer(raw);out=(C.c_ubyte*(new*channels))();d=(C.c_float*(width*channels))();aux=(C.c_float*(width*channels))()
    expected,coeff=original.row(raw,width,new,channels);assert not lib.tw_cubic_row8(buffer,width,new,channels,out,d,aux)
    assert bytes(out)==expected,('row',width,new,channels,bytes(out).hex(),expected.hex())
    assert list(d)==list(coeff),('coeff',width,channels,list(d),coeff)
    row_vectors.extend(bytes(out)+bytes(d));counts['rows']+=1;counts['row_pixels']+=len(out);counts['row_coefficient_values']+=len(d)
 for n in (1,2,3,7,16,32):
  for _ in range(24):
   rows=[bytes(rng.randrange(256) for _ in range(n)) for _ in range(4)];left,right=original.derivatives(*rows);args_rows=[C.create_string_buffer(p) for p in rows]
   for fraction in (0,.0625,.25,.5,.75,.9375,1):
    out=(C.c_ubyte*n)();a=(C.c_float*n)();b=(C.c_float*n)();assert not lib.tw_cubic_vertical8(*args_rows,n,fraction,out,a,b)
    assert bytes(a)==left and bytes(b)==right,('vertical-coeff',n,fraction,bytes(a).hex(),left.hex())
    expected=original.evaluate(rows[1],rows[2],fraction);assert bytes(out)==expected,('vertical-pixel',n,fraction,bytes(out).hex(),expected.hex())
    counts['vertical_cases']+=1;counts['vertical_pixels']+=n
 for sw,sh in ((1,1),(1,3),(2,1),(2,2),(3,3),(4,5),(5,4),(7,3),(8,8),(11,9)):
  for fx,fy in ((1,1),(2,2),(4,4),(3,2),(2,3),(16,8)):
   dw,dh=sw*fx,sh*fy;raw=bytes(rng.randrange(256) for _ in range(sw*sh*3));expected=original.frame(raw,sw,sh,dw,dh)
   buffer=C.create_string_buffer(raw);page=Page(C.addressof(buffer),0,len(raw),sw,sh,sw*3,150,150,2);out=(C.c_ubyte*(dw*dh*3))();work=(C.c_float*(2*sw*3+3*((dw*3+3)&~3)+10*dw*3))()
   assert not lib.tw_cubic_enlarge8(C.byref(page),dw,dh,out,len(out),work,C.sizeof(work));assert bytes(out)==expected,('frame',sw,sh,dw,dh,bytes(out)[:200].hex(),expected[:200].hex())
   cases.append(dict(sw=sw,sh=sh,dw=dw,dh=dh,input=raw.hex(),output_sha256=hashlib.sha256(expected).hexdigest()));frame_vectors.extend(expected);counts['RGB_frames']+=1;counts['RGB_pixels']+=dw*dh
 (HERE/'RGB-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-RGB-vectors.bin').write_bytes(frame_vectors);(HERE/'original-row-vectors.bin').write_bytes(row_vectors)
 result=dict(result='PASS-acquired-spline-vertical-and-RGB-enlargement',compile_argv=args,source_pins={str((native/n).relative_to(ROOT)):hashlib.sha256((native/n).read_bytes()).hexdigest() for n in ('twain_core.h','twain_resample.h','twain_resample.c')},counts=counts,row_vector_sha256=hashlib.sha256(row_vectors).hexdigest(),RGB_vector_sha256=hashlib.sha256(frame_vectors).hexdigest(),RGB_vector_bytes=len(frame_vectors),seconds=time.monotonic()-start,original_memory_copies=original.copies,original_bitmap_row_operations=original.bitmap_rows,asserted_RGB_identity_conversions=original.conversions,original_allocator_executed=False,Windows_execution=False,physical_scan=False,driver_complete=False)
 (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
