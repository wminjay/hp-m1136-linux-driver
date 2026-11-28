"""Acquired SDK rotate-buffer and mirror-line instructions, CRT storage fixtures."""
from pathlib import Path
import hashlib,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCE='extracted/support/ltkrn15u.dll';SHA='4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b'
class Original:
 def __init__(self):
  raw=(ROOT/SOURCE).read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA;p=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);self.size=(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095;m.mem_map(0x10000000,self.size);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x1000000);m.mem_map(0x30000000,0x10000);self.imports={};self.allocations={};self.next=0x20200000
  for group in p.DIRECTORY_ENTRY_IMPORT:
   for item in group.imports:
    address=0x30000100+16*len(self.imports);self.imports[address]=item.name.decode() if item.name else '#'+str(item.ordinal);m.mem_write(item.address,struct.pack('<I',address))
  m.hook_add(unicorn.UC_HOOK_CODE,self.hook)
 def word(self,p):return struct.unpack('<I',self.mu.mem_read(p,4))[0]
 def ret(self,value=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_EIP,self.word(sp));m.reg_write(X.UC_X86_REG_ESP,sp+4);m.reg_write(X.UC_X86_REG_ECX,0xc7c7c7c7);m.reg_write(X.UC_X86_REG_EDX,0xd8d8d8d8)
 def hook(self,m,address,size,_):
  if address not in self.imports:assert 0x10000000<=address<0x10000000+self.size,hex(address);return
  name=self.imports[address];sp=m.reg_read(X.UC_X86_REG_ESP)
  def arg(n):return self.word(sp+4+4*n)
  if name in ('memcpy','memmove'):
   dst,src,n=arg(0),arg(1),arg(2);assert n<0x80000;m.mem_write(dst,bytes(m.mem_read(src,n)));self.ret(dst)
  elif name=='memset':dst,v,n=arg(0),arg(1),arg(2);assert n<0x80000;m.mem_write(dst,bytes([v&255])*n);self.ret(dst)
  elif name in ('malloc','calloc'):
   n=arg(0)*(arg(1) if name=='calloc' else 1);assert 0<n<0x80000;p=self.next;self.next+=(n+63)&~31;assert self.next<0x20f00000;self.allocations[p]=n;m.mem_write(p,(b'\x00' if name=='calloc' else b'\xa5')*n);self.ret(p)
  elif name=='free':p=arg(0);assert p in self.allocations;del self.allocations[p];self.ret()
  else:raise AssertionError(('unexpected SDK OS/CRT import',name,hex(address)))
 def run(self,address,args):
  m=self.mu;sp=0x200f0000;m.mem_write(sp-32,b'\xa5'*128);m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args));m.reg_write(X.UC_X86_REG_ESP,sp);saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
  for r in saved:m.reg_write(r,0x51515151)
  m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80);m.emu_start(address,0x30000000,count=10000000,timeout=3000000)
  assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4+4*len(args) and all(m.reg_read(r)==0x51515151 for r in saved);assert m.reg_read(X.UC_X86_REG_EAX)==1;assert bytes(m.mem_read(sp+64,16))==b'\xa5'*16
 def frame(self,pixels,w,h,pixel,orientation):
  assert 0<=orientation<8 and 0<pixel+1<=4 and 0<w<=513 and 0<h<=513
  bits=1 if pixel==0 else 24 if pixel==2 else 8;line=(w*bits+7)//8;stride=(w*bits+31)//32*4;assert len(pixels)==line*h;raw=b''.join(pixels[y*line:(y+1)*line]+b'\xe7'*(stride-line) for y in range(h));src=0x20010000;dst=0x20090000;self.mu.mem_write(src,raw+bytes(32));self.next=0x20200000;assert not self.allocations
  if orientation&4:
   for y in range(h):self.run(0x10027d10,[src+y*stride,w,bits])
  q=orientation&3;ow,oh=(h,w) if q&1 else (w,h);os=(ow*bits+31)//32*4;self.mu.mem_write(dst,b'\xa5'*(os*oh+32))
  if q==0:output=bytes(self.mu.mem_read(src,stride*h))
  else:
   if q==2:self.run(0x10045a40,[src,dst,w,h,bits])
   else:self.run(0x10045760,[src,dst,int(q==1),w,h,bits])
   assert bytes(self.mu.mem_read(dst+os*oh,32))==b'\xa5'*32;output=bytes(self.mu.mem_read(dst,os*oh))
  assert not self.allocations
  n=(ow*bits+7)//8;packed=bytearray(b''.join(output[y*os:y*os+n] for y in range(oh)))
  if bits==1 and ow%8:
   for y in range(oh):packed[y*n+n-1]&=255<<(8-ow%8)&255
  return bytes(packed)
if __name__=='__main__':
 o=Original()
 for n in range(8):print(n,o.frame(b'abcdef',3,2,1,n))
