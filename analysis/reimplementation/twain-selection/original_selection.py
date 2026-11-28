"""Bounded acquired unrotated tracker conversion/adjustment and mapper.
Actual original coordinate and CRT instructions; SDK dimension access, strings,
logging, window identity/message storage are fixtures. No Windows/USB loaded.
"""
from pathlib import Path
import hashlib,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCE='extracted/catalog/English/ScanDriver/M1130.ds';SHA='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
class Original:
 def __init__(self):
  raw=(ROOT/SOURCE).read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA;p=pefile.PE(data=raw);m=self.mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0,4096);m.mem_write(0,b'\xff'*4);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x40000);m.mem_map(0x30000000,4096);self.imports={}
  for group in p.DIRECTORY_ENTRY_IMPORT:
   for item in group.imports:
    if item.name and (item.name in (b'IsWindow',b'PostMessageW',b'OffsetRect') or item.name.startswith((b'?GetXResolution@LBitmapBase',b'?GetWidth@LBitmapBase',b'?GetHeight@LBitmapBase'))):
     address=0x30000100+16*len(self.imports);self.imports[address]=item.name.decode();m.mem_write(item.address,struct.pack('<I',address))
  assert len(self.imports)==6;self.mu.hook_add(unicorn.UC_HOOK_CODE,self.hook)
 def word(self,address):return struct.unpack('<I',self.mu.mem_read(address,4))[0]
 def put(self,address,*values):self.mu.mem_write(address,struct.pack('<'+'I'*len(values),*(v&0xffffffff for v in values)))
 def rect(self,address):return list(struct.unpack('<4i',self.mu.mem_read(address,16)))
 def ret(self,value=0,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,value&0xffffffff);m.reg_write(X.UC_X86_REG_EIP,self.word(sp));m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_ECX,0xc7c7c7c7);m.reg_write(X.UC_X86_REG_EDX,0xd8d8d8d8)
 def hook(self,m,address,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  if address in self.imports:
   name=self.imports[address]
   if name.startswith('?Get'):
    assert m.reg_read(X.UC_X86_REG_ECX)==0x20018000;self.ret(self.width if name.startswith('?GetWidth') else self.height if name.startswith('?GetHeight') else 1000)
   elif name=='IsWindow':assert self.word(sp+4)==0x50000001;self.ret(1,4)
   elif name=='PostMessageW':assert struct.unpack('<4I',m.mem_read(sp+4,16))==(0x50000001,0x4867,0,0);self.posts+=1;self.ret(1,16)
   else:
    rect,dx,dy=struct.unpack('<Iii',m.mem_read(sp+4,12));v=self.rect(rect);self.put(rect,v[0]+dx,v[1]+dy,v[2]+dx,v[3]+dy);self.ret(1,12)
  elif address==0x1001cd20:self.ret(0x20018000)
  elif address==0x1001bd10:self.ret()
  elif address==0x100255d0:
   out=self.word(sp+4);self.put(out,0x2001b010);self.put(0x2001b00c,2);self.put(0x2001b010,0);self.ret(out)
  else:assert any(a<=address<b for a,b in ((0x10023350,0x10023430),(0x1003a920,0x1003aa00),(0x1000a260,0x1000acf0),(0x10009de0,0x10009e6e),(0x10028f40,0x10029890),(0x1001fed6,0x1001ff12))),hex(address)
 def run(self,address,args=(),this=None):
  m=self.mu;self.posts=0;self.put(0x20008000,0x30000000,*args);m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80);self.put(0x10082a4c,0)
  if this is not None:m.reg_write(X.UC_X86_REG_ECX,this)
  saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
  for r in saved:m.reg_write(r,0x51515151)
  m.emu_start(address,0x30000000,count=100000,timeout=1000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and all(m.reg_read(r)==0x51515151 for r in saved) and m.reg_read(X.UC_X86_REG_FPCW)==0x27f
  return m.reg_read(X.UC_X86_REG_EAX)
 def mapper(self,maximum,minimum,value,low,high):
  result=self.run(0x100233e0,(value,minimum,maximum,low,high));assert self.mu.reg_read(X.UC_X86_REG_ESP)==0x20008004;return result if result<0x80000000 else result-0x100000000
 def hardware_endpoints(self,left,top):
  self.put(0x1007d9ec,left,top);self.mu.reg_write(X.UC_X86_REG_ESP,0x20004000)
  self.mu.emu_start(0x1001fed6,0x1001ff12,count=100,timeout=1000000)
  assert self.mu.reg_read(X.UC_X86_REG_EIP)==0x1001ff12 and self.mu.reg_read(X.UC_X86_REG_ESP)==0x20004000
  return self.word(0x20004134),self.word(0x20004130)
 def context(self,bounds,w,h,roi,tracker,prior):
  self.width,self.height=w,h;self.mu.mem_write(0x20010000,bytes(0x200));self.put(0x20010020,0x50000001);self.put(0x20017020,0x50000001);self.put(0x200100e8,0x20017000);self.put(0x200100c4,*bounds);self.put(0x20010060,*tracker);self.put(0x200100d4,*prior);self.put(0x200187a4,*roi);self.put(0x1007e004,1)
 def to_tracker(self,bounds,w,h,roi):
  self.context(bounds,w,h,roi,[0]*4,[0]*4);self.run(0x1000a260,this=0x20010000);assert self.mu.reg_read(X.UC_X86_REG_ESP)==0x20008004;return dict(tracker=self.rect(0x20010060),minimum=list(struct.unpack('<2I',self.mu.mem_read(0x20010070,8))))
 def from_tracker(self,bounds,w,h,roi,tracker,prior):
  self.context(bounds,w,h,roi,tracker,prior);self.run(0x1000a6e0,this=0x20010000);assert self.mu.reg_read(X.UC_X86_REG_ESP)==0x20008004 and self.posts==1;return self.rect(0x200187a4)
 def adjust(self,clip,minimum,handle,rect):
  self.mu.mem_write(0x20013000,bytes(0x80));self.put(0x20013008,*rect);self.put(0x2001304c,*clip);self.put(0x20013018,*minimum);self.run(0x10028f40,(handle,0x20013008),this=0x20013000);assert self.mu.reg_read(X.UC_X86_REG_ESP)==0x2000800c;return self.rect(0x20013008)
if __name__=='__main__':
 o=Original();print('map',o.mapper(100,0,50,0,1000));print('to',o.to_tracker([0,23,320,463],8500,11690,[1000,2000,3000,5000]));print('from',o.from_tracker([0,23,320,463],8500,11690,[0,0,8500,11690],[1,24,319,462],[1,24,319,462]));print('adjust',o.adjust([12,24,330,462],[38,38],0,[-20,50,200,200]))
