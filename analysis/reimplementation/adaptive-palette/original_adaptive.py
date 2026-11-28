"""Acquired palette constructor, real color count/histogram/box/lookup loops.
Storage allocation, OS colors, full-row/no-region bitmap access remain fixtures.
No whole SDK ColorResBitmap, Windows, device, or real pixel reading.
"""
from pathlib import Path
import hashlib,importlib.util,json,struct
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('adaptive_palette_kernel_base',ROOT/'analysis/reimplementation/twain-palette-init/original_palette.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class Adaptive(base.Palette):
 def __init__(self):
  super().__init__();self.allowed.extend([(0x10027f30,0x10028290),(0x10029400,0x100295a0),(0x10029b20,0x1002a2c0)]);self.boxes=0
 def guard(self,m,a,size,_):
  if a==0x1002a256:self.boxes=m.reg_read(X.UC_X86_REG_EBP)
  if a==0x10046370:
   sp=m.reg_read(X.UC_X86_REG_ESP);bitmap,out,row,n=struct.unpack('<4I',m.mem_read(sp+4,16));assert bitmap==0x20010000 and row<self.height and n==self.stride;m.mem_write(out,self.raster[row*self.stride:(row+1)*self.stride]);self.mark('source-BGR24-row-storage-fixture');self.ret(n,16);return
  super().guard(m,a,size,_)
 def build(self,pixels,width,height,stride,maximum=256,reserved=0,fast=0):
  assert len(pixels)==stride*height and stride>=3*width;self.raster=pixels;self.width=width;self.height=height;self.stride=stride;self.reserved=reserved;self.dc=True;self.palette_device=True;self.actual_count=True;self.cursor=0x20100000;self.allocations=set();self.boxes=0;m=self.mu;m.mem_write(0x10000000,self.image)
  for address,body in self.patches:m.mem_write(address,body)
  m.mem_write(0x20080000,bytes(0x400));self.os_colors=bytes((i*(17+c*26)+c*39+13)&255 for i in range(256) for c in range(4))
  source=[0]*42;source[0]=168;source[3]=width;source[4]=height;source[5]=24;source[6]=stride;source[9]=1;source[13]=1;source[14]=stride*height;m.mem_write(0x20010000,struct.pack('<42I',*source));target=source[:];target[5]=8;target[10]=maximum;m.mem_write(0x20011000,struct.pack('<42I',*target));m.mem_write(0x20012000,bytes(4096));m.mem_write(0x20012004,struct.pack('<I',maximum))
  stack=0x20078000;flags=8|(0x400 if fast else 0);m.mem_write(stack,struct.pack('<10I',0x30000000,0x20010000,0x20011000,flags,0,0x20012000,0x20012004,0x20013000,0x20014000,0x20012008));m.reg_write(X.UC_X86_REG_ESP,stack);m.reg_write(X.UC_X86_REG_EAX,0);m.emu_start(0x10005830,0x30000000,timeout=50000000,count=100000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_EAX)==1
  count=self.word(0x20011028);address=self.word(0x2001102c);palette=bytes(m.mem_read(address,4*count));table=self.word(0x20012008);mapping=bytes(m.mem_read(table,131072)) if table else bytes(131072);dither=self.word(0x20012000);return struct.pack('<I',count)+palette+bytes(1024-len(palette))+struct.pack('<II',int(bool(table)),dither)+mapping
if __name__=='__main__':
 m=Adaptive()
 for n,maxi,reserved in [(2,256,0),(512,256,0),(512,256,20),(512,16,3)]:
  pixels=bytes(v for i in range(n) for v in (i&255,(i>>8)&255,(i*71)&255));raw=m.build(pixels,n,1,n*3,maxi,reserved);print(json.dumps(dict(pixels=n,max= maxi,reserved=reserved,count=struct.unpack_from('<I',raw)[0],match_dither=struct.unpack_from('<II',raw,1028),boxes=m.boxes,sha256=hashlib.sha256(raw).hexdigest())))
 print(json.dumps(m.stats))
