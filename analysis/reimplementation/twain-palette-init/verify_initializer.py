"""Run acquired InitializePalette using C++ object/storage fixtures and acquired
kernel palette construction, actual black24 color count, GetBitmapColors and
DS BGR->TW_ELEMENT8 conversion. No Windows/GDI execution or bitmap dithering.
"""
from pathlib import Path
import hashlib,json,struct,time
import pefile,unicorn
from unicorn import x86_const as X
from original_palette import Palette,HERE,ROOT
SLOTS=[0x1007d0f8,0x1007ccf0,0x1007d500,0x1007c8e8]
class Initialize:
 def __init__(self):
  self.kernel=Palette();self.source=ROOT/'extracted/catalog/English/ScanDriver/M1130.ds';raw=self.source.read_bytes();assert hashlib.sha256(raw).hexdigest()=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253';p=pefile.PE(data=raw);self.image=p.get_memory_mapped_image();self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,self.image);m.mem_map(0,0x1000);m.mem_map(0x20000000,0x40000);m.mem_map(0x30000000,0x10000);self.imports={};self.patches=[];self.stats={}
  for g in p.DIRECTORY_ENTRY_IMPORT:
   for i in g.imports:
    a=0x30001000+16*len(self.imports);self.imports[a]=i.name.decode() if i.name else '#'+str(i.ordinal);self.patches.append((i.address,struct.pack('<I',a)))
  m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def word(self,a):return struct.unpack('<I',self.mu.mem_read(a,4))[0]
 def ret(self,value=0,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=self.word(sp);m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
 def mark(self,n):self.stats[n]=self.stats.get(n,0)+1
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP);this=m.reg_read(X.UC_X86_REG_ECX)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
  if a in self.imports:
   name=self.imports[a]
   if name.startswith('??0LBitmap@'):m.mem_write(this,bytes(968));self.objects[this]=None;self.mark('C++-bitmap-constructor-storage-fixture');self.ret(this)
   elif name.startswith('??1LBitmap@'):self.objects.pop(this);self.mark('C++-bitmap-destructor-storage-fixture');self.ret()
   elif name.startswith('??4LBitmap@'):source=args(1)[0];assert self.objects[source]=='black24';self.objects[this]='black24';self.mark('C++-bitmap-copy-storage-fixture');self.ret(this,4)
   elif name.startswith('?Create@LBitmapBase@'):
    assert args(9)==(100,100,24,0,0,1,1,0,0);self.objects[this]='black24';self.mark('C++-Create-100x100-black24-mapping-fixture');self.ret(1,36)
   elif name.startswith('?ColorRes@LBitmapBase@'):
    bits,flags,pal,hpal,colors=args(5);assert (bits,pal,hpal,colors)==(8,0,0,0) and flags in (1,64,8) and self.objects[this]=='black24';count,data=self.kernel.run(flags,self.reserved,dc=self.dc,palette_device=self.palette_device,actual_count=True);self.objects[this]=(count,data);self.steps.append(dict(flags=flags,count=count,sha256=hashlib.sha256(data).hexdigest()));self.mark('C++-ColorRes-palette-only-bridge-no-pixel-dither');self.ret(1,20)
   elif name.startswith('?GetColors@LBitmapBase@'):
    start,count,out=args(3);assert (start,count)==(0,256);n,data=self.objects[this];k=self.kernel;km=k.mu;assert k.word(0x20011028)==n and bytes(km.mem_read(k.word(0x2001102c),4*n))==data;initial=bytes(m.mem_read(out,1024));km.mem_write(0x20016000,initial);stack=0x20078000;km.mem_write(stack,struct.pack('<5I',0x30000000,0x20011000,0,256,0x20016000));km.reg_write(X.UC_X86_REG_ESP,stack);km.emu_start(0x1002d410,0x30000000,timeout=1000000,count=10000);assert km.reg_read(X.UC_X86_REG_EIP)==0x30000000;value=km.reg_read(X.UC_X86_REG_EAX);body=bytes(km.mem_read(0x20016000,1024));assert body[:4*n]==data and body[4*n:]==initial[4*n:];m.mem_write(out,body);self.mark('C++-GetColors-bridge-acquired-kernel-copy');self.ret(value,12)
   else:raise AssertionError(('unhandled import',name,hex(a)))
   return
  if a in (0x1001bd10,0x10023ec0):self.mark('diagnostic-formatting-fixture');self.ret();return
  assert 0x10009920<=a<0x10009bb0 or 0x100097a0<=a<0x100097e0 or 0x1003a56c<=a<0x1003a57b,hex(a)
 def run(self,reserved,*,dc=True,palette_device=True,seed=0):
  self.reserved=reserved;self.dc=dc;self.palette_device=palette_device;self.objects={};self.steps=[];m=self.mu;m.mem_write(0x10000000,self.image)
  for address,body in self.patches:m.mem_write(address,body)
  for slot,va in enumerate(SLOTS):m.mem_write(va,bytes((seed+slot*71+i*19)&255 for i in range(1028)))
  stack=0x20030000;m.mem_write(stack,struct.pack('<I',0x30000000));m.reg_write(X.UC_X86_REG_ESP,stack);m.emu_start(0x10009920,0x30000000,timeout=5000000,count=20000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and not self.objects
  return b''.join(bytes(m.mem_read(a,1028)) for a in SLOTS)
def main():
 begin=time.monotonic();model=Initialize();vectors=bytearray();records=[]
 for n in range(257):
  body=model.run(n,seed=n&255);records.append(dict(reserved=n,dc=True,palette_device=True,seed=n&255,offset=len(vectors),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),steps=model.steps));vectors.extend(body)
 for dc,device in [(False,True),(True,False)]:
  body=model.run(20,dc=dc,palette_device=device,seed=197);records.append(dict(reserved=20,dc=dc,palette_device=device,seed=197,offset=len(vectors),bytes=len(body),sha256=hashlib.sha256(body).hexdigest(),steps=model.steps));vectors.extend(body)
 (HERE/'original-initializer-cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-initializer-vectors.bin').write_bytes(vectors)
 result=dict(result='PASS-acquired-InitializePalette-palette-kernel-color-count-and-partial-GetColors-with-object-row-GDI-fixtures',cases=len(records),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),seconds=time.monotonic()-begin,DS_substitutions=model.stats,kernel_substitutions=model.kernel.stats,actual_black24_color_count=True,actual_palette_selection_and_system_reservation=True,actual_GetBitmapColors=True,actual_DS_InitializePalette_and_conversion=True,CXX_object_storage_and_pixel_ColorRes_bridge=True,black24_rows_fixture=True,GDI_fixture=True,Windows_execution=False,physical_scan=False,driver_complete=False)
 (HERE/'original-initializer-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
