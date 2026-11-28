"""Execute acquired preview fit and CRT truncation. SDK Copy/Size are fixtures.
No original SDK, Windows process, GUI, USB or image acquisition is loaded.
"""
from pathlib import Path
import hashlib,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCE='extracted/catalog/English/ScanDriver/M1130.ds'
SHA='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
class Fit:
 def __init__(self):
  raw=(ROOT/SOURCE).read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA
  pe=pefile.PE(data=raw);assert pe.OPTIONAL_HEADER.ImageBase==0x10000000
  imports={i.address:i.name for g in pe.DIRECTORY_ENTRY_IMPORT for i in g.imports}
  assert imports[0x1005534c]==b'?GetWidth@LBitmapBase@@QAEHXZ' and imports[0x10055348]==b'?GetHeight@LBitmapBase@@QAEHXZ'
  self.mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m=self.mu
  m.mem_map(0x10000000,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,pe.get_memory_mapped_image());m.mem_map(0x20000000,0x100000);m.mem_map(0x30000000,4096)
  m.mem_write(0x1005534c,struct.pack('<I',0x30000100));m.mem_write(0x10055348,struct.pack('<I',0x30000110));m.mem_write(0x20011000,struct.pack('<I',0x20012000));m.mem_write(0x200120c0,struct.pack('<I',0x30000120));m.mem_write(0x20012134,struct.pack('<I',0x30000130));m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def ret(self,value,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
 def guard(self,m,address,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,n*4))
  if address in (0x30000100,0x30000110):
   assert m.reg_read(X.UC_X86_REG_ECX)==0x20010000;self.calls.append('width' if address==0x30000100 else 'height');self.ret(self.sw if address==0x30000100 else self.sh)
  elif address==0x30000120:
   assert m.reg_read(X.UC_X86_REG_ECX)==0x20011000 and args(1)==(0x20010000,);self.calls.append('Copy');self.ret(self.copy_result,4)
  elif address==0x30000130:
   assert m.reg_read(X.UC_X86_REG_ECX)==0x20011000;self.dimensions=args(3);assert self.dimensions[2]==4;self.calls.append('Size');self.ret(self.size_result,12)
  elif not (0x100273f0<=address<0x100274f1 or 0x1003a920<=address<0x1003aa00):raise AssertionError(hex(address))
 def fit(self,sw,sh,cw,ch,fast=0,copy=1,size=1,left=0,top=0):
  m=self.mu;self.sw,self.sh=sw,sh;self.copy_result,self.size_result=copy,size;self.dimensions=None;self.calls=[]
  m.mem_write(0x10082a4c,struct.pack('<I',fast));m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff)
  m.mem_write(0x20008000,struct.pack('<7I',0x30000000,0x20010000,0x20011000,left,top,left+cw,top+ch))
  saved=[(r,0x71625384+i) for i,r in enumerate((X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI))]
  for r,v in saved:m.reg_write(r,v)
  m.emu_start(0x100273f0,0x30000000,count=10000,timeout=1000000)
  assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==0x20008004
  assert all(m.reg_read(r)==v for r,v in saved)
  return self.dimensions,m.reg_read(X.UC_X86_REG_EAX)&255,list(self.calls)
