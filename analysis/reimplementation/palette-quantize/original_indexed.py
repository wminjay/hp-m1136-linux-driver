"""Acquired mode1 RGB24->indexed8 with real classification/cache/matcher/error
loops. Read-only inheritance of the earlier SDK emulator; allocator and byte
copy/clear imports are fixtures. No OS loading, image acquisition or GDI.
"""
from pathlib import Path
import hashlib,importlib.util,json,struct,sys
import unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
sys.path.insert(0,str(ROOT/'analysis/reimplementation/twain-resample-color'))
spec=importlib.util.spec_from_file_location('acquired_indexed_base',ROOT/'analysis/reimplementation/twain-resample-color/original_model.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class Indexed(base.Reference):
 def __init__(self):
  super().__init__();self.counts={};self.extra=[(0x100537f0,0x10053890),(0x1002e020,0x1002e1a0),(0x1005cb00,0x1005cb80)]
  raw=(ROOT/'extracted/support/ltkrn15u.dll').read_bytes();assert hashlib.sha256(raw).hexdigest()=='4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b'
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,n*4))
  if a in (0x100537f0,0x1002e020,0x1005cb00):self.counts[hex(a)]=self.counts.get(hex(a),0)+1
  if any(lo<=a<hi for lo,hi in self.extra):return
  if a in (0x1005ea92,0x1005ea8c):
   dst,value,n=args(3);assert n<=1100000;m.mem_write(dst,bytes(m.mem_read(value,n)) if a==0x1005ea92 else bytes([value&255])*n);self.copies+=1;self.ret(dst);return
  if a in self.imports and self.imports[a] in (b'malloc',b'free'):
   value=args(1)[0]
   if self.imports[a]==b'malloc':
    assert 0<value<=1100000;address=self.cursor;self.cursor+=(value+15)&~15;assert self.cursor<0x203f0000;self.allocator[address]=value;m.mem_write(address,bytes([0xa5])*value);self.ret(address)
   else:assert value in self.allocator;self.allocator.pop(value);self.ret()
   return
  super().guard(m,a,size,_)
 def start(self,width,palette,match=None):
  assert 1<=len(palette)//4<=256 and len(palette)%4==0;self.width=width;self.cursor=0x20200000;self.allocator={};fields=[0]*42;fields[0]=168;fields[3]=width;fields[4]=1;fields[5]=24;fields[9]=1;fields[13]=1;fields[16]=1
  self.mu.mem_write(0x20010000,struct.pack('<42I',*fields));self.mu.mem_write(0x20180000,palette);
  if match is not None:self.mu.mem_write(0x20190000,match)
  self.run(0x1005cb80,[0x20010000,0x20180000,len(palette)//4,8,0x20190000 if match is not None else 0],[]);assert self.mu.reg_read(X.UC_X86_REG_EAX)==1;self.context=struct.unpack('<I',self.mu.mem_read(0x2001003c,4))[0]
  return struct.unpack('<I',self.mu.mem_read(self.context+0x814,4))[0]
 def row(self,raw):
  assert len(raw)==self.width*3;source=0x20100000;target=0x20140000;self.mu.mem_write(source,raw+bytes([0xa5])*16);self.mu.mem_write(target,bytes([0xa5])*(self.width+16));self.run(0x10059e20,[0x20010000,source,target],[]);assert self.mu.reg_read(X.UC_X86_REG_EAX)==1
  assert bytes(self.mu.mem_read(source,len(raw)))==raw and bytes(self.mu.mem_read(target+self.width,16))==b'\xa5'*16
  errors=b''.join(bytes(self.mu.mem_read(struct.unpack('<I',self.mu.mem_read(self.context+o,4))[0],4*(self.width+2))) for o in (0x824,0x830,0x83c));return bytes(self.mu.mem_read(target,self.width)),errors
 def finish(self):self.stop_dither()
 def nearest(self,palette,r,g,b):
  self.mu.mem_write(0x20180000,palette);self.run(0x1002e020,[0x20180000,len(palette)//4,r,g,b],[]);return self.mu.reg_read(X.UC_X86_REG_EAX)
if __name__=='__main__':
 import pefile
 p=pefile.PE(str(ROOT/'extracted/support/ltkrn15u.dll'));m=Indexed()
 for addr in (0x6fd50,0x6f558):
  palette=p.get_data(addr,1024);kind=m.start(6,palette);out,errors=m.row(bytes([50,50,50,51,51,51,254,254,254,255,255,255,63,31,31,64,32,32]));m.finish();print(json.dumps(dict(kind=kind,output=list(out),errors_sha256=hashlib.sha256(errors).hexdigest())))
 print(m.counts)
