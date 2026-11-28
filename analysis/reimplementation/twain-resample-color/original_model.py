"""Differential acquired spline/vertical math and RGB image enlargement.
No OS PE loading. Original allocators/bitmap row storage are substituted;
RGB24 identity-format conversion is asserted, never used for Gray/BW claims.
"""
from pathlib import Path
import ctypes as C,hashlib,json,random,struct,subprocess,time
import pefile,unicorn
from unicorn import x86_const as X
from kernel_base import Kernel,HERE,ROOT
class Reference(Kernel):
 def __init__(self):
  super().__init__();self.copies=0;self.allocator={};self.cursor=0x20200000;self.source=b'';self.output=bytearray();self.bitmap_rows=0;self.conversions=0
  p=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'));self.imports={}
  for g in p.DIRECTORY_ENTRY_IMPORT:
   for i in g.imports:
    if i.name in (b'malloc',b'free',b'TlsGetValue'):
     a=0x30000100+len(self.imports)*16;self.imports[a]=i.name;self.mu.mem_write(i.address,struct.pack('<I',a))
  assert set(self.imports.values())=={b'malloc',b'free',b'TlsGetValue'}
  self.mu.mem_write(0x2007802c,bytes(self.mu.mem_read(0x100713e4,12)))
 def ret(self,value=1,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);ret=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,ret)
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
  if a in (0x1005ea92,0x1005ea8c):
   dst,src,n=args(3);assert n<200000
   m.mem_write(dst,bytes(m.mem_read(src,n)) if a==0x1005ea92 else bytes([src&255])*n);self.copies+=1;self.ret(dst)
  elif a in self.imports:
   value=args(1)[0]
   if self.imports[a]==b'TlsGetValue':
    assert value==struct.unpack('<I',m.mem_read(0x10065208,4))[0];self.ret(0x20078000,4)
   elif self.imports[a]==b'malloc':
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
  elif a==0x1002d250:
   assert args(1)[0]==0x20010000 and self.pixel==1;self.ret(1,4)
  elif a==0x1002a920:
   bitmap,start,count,target=args(4);assert bitmap==0x20011000 and not start and count==2 and self.pixel==0
   m.mem_write(target,bytes([0,0,0,0,255,255,255,0]));self.ret(2,16)
  elif a==0x100537f0:
   one,two,n=args(3);assert n==8 and bytes(m.mem_read(one,n))==bytes(m.mem_read(two,n));self.ret(0,12)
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
 def convert(self,raw,width,old,new,old_order=None,new_order=None):
  m=self.mu;target=0x20070000;m.mem_write(target,raw+bytes([0xa5])*(3*width+32-len(raw)))
  self.run(0x1001d150,[target,width,old,new,(0 if old!=24 else 1) if old_order is None else old_order,(1 if new==24 else 0) if new_order is None else new_order,0,0,0,0,7],[])
  assert m.reg_read(X.UC_X86_REG_EAX)==1
  size=3*width if new==24 else width
  return bytes(m.mem_read(target,size))
 def start_dither(self,width):
  self.sw=self.dw=width;self.pixel=0;self.cursor=0x20200000;self.allocator={};fields=[0]*42;fields[0]=0xa8;fields[3]=width;fields[4]=1;fields[5]=24;fields[9]=1;fields[13]=1;fields[16]=1
  self.mu.mem_write(0x20010000,struct.pack('<42I',*fields));self.run(0x1005cb80,[0x20010000,0,2,1,0],[]);assert self.mu.reg_read(X.UC_X86_REG_EAX)==1
 def dither(self,raw,width):
  assert len(raw)==3*width;target=0x20070000;self.mu.mem_write(target,raw+bytes([0xa5])*16);self.run(0x10059e20,[0x20010000,target,target],[]);assert self.mu.reg_read(X.UC_X86_REG_EAX)==1
  result=bytearray(self.mu.mem_read(target,(width+7)//8))
  if width&7:result[-1]&=(255<<(8-(width&7)))&255
  return bytes(result)
 def stop_dither(self):
  self.run(0x1005d430,[0x20010000],[]);assert not self.allocator
 def frame(self,pixels,sw,sh,dw,dh,pixel):
  self.pixel=pixel;self.sw,self.sh,self.dw,self.dh=sw,sh,dw,dh;bits=(1,8,24)[pixel];self.ss=((sw*bits+31)//32)*4;self.ds=((dw*bits+31)//32)*4;logical=(sw*bits+7)//8
  self.source=b''.join(pixels[y*logical:(y+1)*logical]+bytes([0xe7])*(self.ss-logical) for y in range(sh));self.output=bytearray([0xa5]*(self.ds*dh));self.cursor=0x20200000;self.allocator={}
  for address,w,h,stride in ((0x20010000,sw,sh,self.ss),(0x20011000,dw,dh,self.ds)):
   fields=[0]*42;fields[0]=0xa8;fields[3:7]=[w,h,bits,stride];fields[9]=1;fields[10]=2 if pixel==0 else 256 if pixel==1 else 0;fields[13]=0;fields[14]=stride*h;fields[18]=fields[19]=150;fields[27]=fields[34]=7;fields[35]=100;self.mu.mem_write(address,struct.pack('<42I',*fields))
  self.run(0x10036590,[0x20010000,0x20011000,0xa8],[]);assert self.mu.reg_read(X.UC_X86_REG_EAX)==1 and not self.allocator
  logical=(dw*bits+7)//8;rows=[]
  for y in range(dh):
   raw=bytearray(self.output[y*self.ds:y*self.ds+logical])
   if pixel==0 and dw&7:raw[-1]&=(255<<(8-(dw&7)))&255
   rows.append(bytes(raw))
  return b''.join(rows)
