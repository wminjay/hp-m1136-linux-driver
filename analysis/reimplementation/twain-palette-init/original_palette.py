"""Acquired kernel palette construction; storage/GDI fixtures, no OS loading."""
from pathlib import Path
import hashlib,json,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Palette:
 def __init__(self):
  self.source=ROOT/'extracted/support/ltkrn15u.dll';raw=self.source.read_bytes();assert hashlib.sha256(raw).hexdigest()=='4eed2333beb66899129f23843c7fd95adc6360b5b9aeabab9730e588c5467c5b';p=pefile.PE(data=raw);self.image=p.get_memory_mapped_image();self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,self.image);m.mem_map(0x20000000,0x1000000);m.mem_map(0x30000000,0x10000);self.imports={};self.patches=[]
  for g in p.DIRECTORY_ENTRY_IMPORT:
   for i in g.imports:
    a=0x30001000+16*len(self.imports);self.imports[a]=i.name.decode() if i.name else '#'+str(i.ordinal);self.patches.append((i.address,struct.pack('<I',a)))
  self.allowed=[(int(a,16),int(a,16)+int(size)) for line in (ROOT/'analysis/full-driver/decompiled/ltkrn15u.dll-14c-4eed2333be/functions.tsv').read_text().splitlines()[1:] if len(parts:=line.split('\t'))>2 for a,name,size in [parts[:3]] if name in {'FUN_10005830','FUN_10005590','FUN_1002a500','FUN_1002a680','L_SetBitmapNewPalette','L_CreateNewPalette','L_GetBitmapPaletteEntries','L_GetBitmapColors','L_GetBitmapColorCountExt','FUN_10029b20','L_SetStatusCallBack','L_GetStatusCallBack','FUN_100211d0','FUN_10021230','__security_check_cookie','memcpy','memset'}]
  self.allowed.extend([(0x10005d46,0x10005d54),(0x100056ba,0x100056c0),(0x100054eb,0x10005511),(0x10029c2a,0x10029c30)]);self.stats={};m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def word(self,a):return struct.unpack('<I',self.mu.mem_read(a,4))[0]
 def ret(self,value=0,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=self.word(sp);m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
 def mark(self,n):self.stats[n]=self.stats.get(n,0)+1
 def alloc(self,n,zero):
  assert 0<n<=0x210000;out=self.cursor;self.cursor+=(n+31)&~31;assert self.cursor<0x20f00000;self.allocations.add(out);self.mu.mem_write(out,(b'\0' if zero else b'\xa5')*n);return out
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
  if a in self.imports:
   name=self.imports[a];self.mark(name+'-fixture')
   if name=='malloc':self.ret(self.alloc(args(1)[0],False))
   elif name=='calloc':n,k=args(2);self.ret(self.alloc(n*k,True))
   elif name=='free':address=args(1)[0];assert not address or address in self.allocations;self.allocations.discard(address);self.ret()
   elif name=='GlobalAlloc':flags,n=args(2);assert flags==0x42;self.ret(self.alloc(n,True),8)
   elif name in ('GlobalLock','GlobalHandle'):self.ret(args(1)[0],4)
   elif name=='GlobalUnlock':self.ret(1,4)
   elif name=='GlobalFree':self.allocations.discard(args(1)[0]);self.ret(0,4)
   elif name=='memcpy':dst,src,n=args(3);m.mem_write(dst,bytes(m.mem_read(src,n)));self.ret(dst)
   elif name=='memset':dst,value,n=args(3);m.mem_write(dst,bytes([value&255])*n);self.ret(dst)
   elif name=='TlsGetValue':self.ret(0x20080000,4)
   elif name=='SetRect':out,l,t,r,b=args(5);m.mem_write(out,struct.pack('<4I',l,t,r,b));self.ret(1,20)
   elif name=='GetDC':assert args(1)==(0,);self.ret(0x50000001 if self.dc else 0,4)
   elif name=='ReleaseDC':assert args(2)==(0,0x50000001);self.ret(1,8)
   elif name=='GetDeviceCaps':
    dc,kind=args(2);assert dc==0x50000001;self.ret({38:256 if self.palette_device else 0,106:self.reserved,104:256}[kind],8)
   elif name=='GetSystemPaletteEntries':
    dc,start,count,out=args(4);assert dc==0x50000001 and start+count<=256;m.mem_write(out,self.os_colors[4*start:4*(start+count)]);self.ret(count,16)
   else:raise AssertionError(('unhandled import',name,hex(a)))
   return
  if a in (0x10002b90,0x100027d0):self.mark('bitmap-lock-release-storage-fixture');self.ret(0,4);return
  if a==0x10046370:
   bitmap,out,row,n=args(4);assert bitmap==0x20010000 and row<self.height and n==self.width*3;m.mem_write(out,bytes(n));self.mark('black-bitmap-row-storage-fixture');self.ret(n,16);return
  if a==0x10003d10 and not self.actual_count:
   bitmap,count,out=args(3);assert bitmap==0x20010000 and 0<self.word(count)<=256;m.mem_write(count,struct.pack('<I',1));m.mem_write(out,bytes(4));self.mark('validated-one-black-color-count-fixture');self.ret(1,12);return
  assert any(lo<=a<hi for lo,hi in self.allowed),('outside',hex(a))
 def run(self,flags,reserved,*,dc=True,palette_device=True,actual_count=False,width=100,height=100):
  self.reserved=reserved;self.dc=dc;self.palette_device=palette_device;self.actual_count=actual_count;self.width=width;self.height=height;self.cursor=0x20100000;self.allocations=set();m=self.mu;m.mem_write(0x10000000,self.image)
  for address,body in self.patches:m.mem_write(address,body)
  m.mem_write(0x20080000,bytes(0x400));self.os_colors=bytes((i*(17+c*26)+c*39+13)&255 for i in range(256) for c in range(4)) # PALETTEENTRY RGB+flags
  source=[0]*42;source[0]=168;source[3]=width;source[4]=height;source[5]=24;source[6]=width*3;source[9]=1;source[13]=0;source[14]=width*height*3;m.mem_write(0x20010000,struct.pack('<42I',*source));target=source[:];target[5]=8;target[10]=256;m.mem_write(0x20011000,struct.pack('<42I',*target));m.mem_write(0x20012000,bytes(4096));m.mem_write(0x20012004,struct.pack('<I',256))
  stack=0x20078000;call=[0x30000000,0x20010000,0x20011000,flags,0,0x20012000,0x20012004,0x20013000,0x20014000,0x20012008];m.mem_write(stack,struct.pack('<10I',*call));m.reg_write(X.UC_X86_REG_ESP,stack);m.reg_write(X.UC_X86_REG_EAX,0)
  m.emu_start(0x10005830,0x30000000,timeout=5000000,count=2000000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000,(hex(m.reg_read(X.UC_X86_REG_EIP)),flags,reserved);rc=m.reg_read(X.UC_X86_REG_EAX);assert rc==1,hex(rc)
  count=self.word(0x20011028);palette=self.word(0x2001102c);data=bytes(m.mem_read(palette,count*4));return count,data
if __name__=='__main__':
 p=Palette()
 for flags,n,actual in [(1,0,False),(64,0,False),(8,0,True),(8,20,True),(8,171,False),(8,255,False),(8,256,False)]:
  count,data=p.run(flags,n,actual_count=actual);print(json.dumps(dict(flags=flags,reserved=n,actual_color_count=actual,count=count,sha256=hashlib.sha256(data).hexdigest(),first=list(data[:8]),last=list(data[-8:]))))
 print(json.dumps(p.stats))
