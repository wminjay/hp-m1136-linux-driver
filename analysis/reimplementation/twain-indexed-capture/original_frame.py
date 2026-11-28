"""Acquired full index8 resizer with palette fixtures and actual gray test.
Read-only reuse of prior models. No OS, USB or whole SDK ColorRes acceptance.
"""
from pathlib import Path
import importlib.util,struct,sys
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def module(name,path):
 spec=importlib.util.spec_from_file_location(name,path);m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m);return m
indexed=module('frame_indexed_base',HERE.parent/'palette-quantize/original_indexed.py')
adaptive=module('frame_adaptive_base',HERE.parent/'adaptive-palette/original_adaptive.py')
class Resizer(indexed.Indexed):
 def __init__(self):
  super().__init__();self.events={};self.extra.append((0x10013090,0x10013090+3061))
 def mark(self,name):self.events[name]=self.events.get(name,0)+1
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,n*4))
  if 0x1002d180<=a<0x1002d410:
   if a in (0x1002d180,0x1002d250):self.mark(hex(a))
   return
  if a==0x1005d430:
   self.last_context=struct.unpack('<I',m.mem_read(args(1)[0]+0x3c,4))[0]
  if a in (0x1002a920,0x1002d410):
   bitmap,start,count,out=args(4);assert bitmap in (0x20010000,0x20011000) and not start and count==len(self.palette)//4;m.mem_write(out,self.palette);self.mark('palette-storage-fixture');self.ret(count if a==0x1002a920 else 1,16);return
  if a in (0x1001d5f0,0x1001d6b0,0x1001d760):self.mark('default-setting-fixture');self.ret(1 if a==0x1001d760 else 150);return
  if a in (0x10046370,0x10046960):
   bitmap,buffer,y,n=args(4)
   if a==0x10046370:assert bitmap==0x20010000 and y<self.sh and n==self.ss;m.mem_write(buffer,self.source[y*self.ss:(y+1)*self.ss])
   else:assert bitmap==0x20011000 and y<self.dh and n==self.ds;self.output[y*self.ds:(y+1)*self.ds]=m.mem_read(buffer,n)
   self.mark('bitmap-row-storage-fixture');self.ret(n,16);return
  super().guard(m,a,size,_)
 def run(self,a,args,registers):
  m=self.mu;self.outside=[];m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.mem_write(0x20008000,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args))
  for r,v in registers:m.reg_write(r,v)
  m.emu_start(a,0x30000000,timeout=300000000,count=600000000);assert not self.outside and m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(self.outside,hex(m.reg_read(X.UC_X86_REG_EIP)))
 def frame(self,pixels,sw,sh,dw,dh,palette):
  self.palette=palette;self.sw,self.sh,self.dw,self.dh=sw,sh,dw,dh;self.pixel=3;self.ss=(sw+3)&~3;self.ds=(dw+3)&~3;assert len(pixels)==sw*sh
  self.source=b''.join(pixels[y*sw:(y+1)*sw]+bytes([0xe7])*(self.ss-sw) for y in range(sh));self.output=bytearray([0xa5]*(self.ds*dh));self.cursor=0x20200000;self.allocator={}
  for address,w,h,stride in ((0x20010000,sw,sh,self.ss),(0x20011000,dw,dh,self.ds)):
   fields=[0]*42;fields[0]=168;fields[3:7]=[w,h,8,stride];fields[9]=1;fields[10]=len(palette)//4;fields[13]=0;fields[14]=stride*h;fields[18]=fields[19]=150;fields[27]=fields[34]=7;fields[35]=100;self.mu.mem_write(address,struct.pack('<42I',*fields))
  self.run(0x10036590,[0x20010000,0x20011000,168],[]);assert self.mu.reg_read(X.UC_X86_REG_EAX)==1 and not self.allocator
  return b''.join(self.output[y*self.ds:y*self.ds+dw] for y in range(dh))
