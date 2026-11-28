"""Execute the acquired x86 MEMORY row routine with explicit storage fixtures.
No Windows, scanner, SDK C++ object construction or whole DS wrapper execution.
"""
from pathlib import Path
import ctypes as C
import hashlib,json,struct,subprocess,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCE=ROOT/'extracted/catalog/English/ScanDriver/M1130.ds'
SHA='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
BITMAP=0x20010000;VTABLE=0x20018000;OWNER=0x20011000;PROGRESS=0x20012000;DESCRIPTOR=0x20013000;WINDOW=0x20014000;BUFFER=0x20200010;ROW=0x20400000;STACK=0x20008000;RETURN=0x30000000;HANDLE=0x50000001;GETROW=0x3000f000
class Original:
 def __init__(self):
  raw=SOURCE.read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA;p=pefile.PE(data=raw);self.image=p.get_memory_mapped_image();self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_map(0x20000000,0x1000000);m.mem_map(RETURN,0x10000);m.mem_map(0,4096);self.imports={};self.patches=[];self.stats={};self.visited=set()
  for group in p.DIRECTORY_ENTRY_IMPORT:
   for item in group.imports:
    address=RETURN+0x1000+16*len(self.imports);self.imports[address]=(item.address,item.name.decode() if item.name else '#'+str(item.ordinal));self.patches.append((item.address,struct.pack('<I',address)))
  self.allowed=[(0x10020ed0,0x10021856),(0x10022320,0x10022348),(0x10022380,0x100223e4),(0x10023db0,0x10023de1)];m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def word(self,address):return struct.unpack('<I',self.mu.mem_read(address,4))[0]
 def put(self,address,value):self.mu.mem_write(address,struct.pack('<I',value))
 def mark(self,name):self.stats[name]=self.stats.get(name,0)+1
 def ret(self,value=0,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=self.word(sp);m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EIP,target)
 def guard(self,m,address,size,_):
  self.visited.add(address);sp=m.reg_read(X.UC_X86_REG_ESP);ecx=m.reg_read(X.UC_X86_REG_ECX)
  def args(n):return struct.unpack('<'+'I'*n,m.mem_read(sp+4,n*4))
  if address in self.imports:
   slot,name=self.imports[address];self.mark(name+' fixture')
   if slot==0x10055350:self.lbuffer=ecx;self.ret(ecx)
   elif slot in (0x1005533c,0x10055340):assert ecx==self.lbuffer;self.ret()
   elif slot==0x10055344:assert ecx==self.lbuffer;self.ret(ROW)
   elif slot in (0x10055348,0x1005534c,0x10055394):assert ecx==BITMAP;self.ret(self.h if slot==0x10055348 else self.w if slot==0x1005534c else self.view)
   elif name=='GlobalLock':assert args(1)==(HANDLE,) and not self.locked;self.locked=True;self.locks+=1;self.ret(BUFFER,4)
   elif name=='GlobalUnlock':assert args(1)==(HANDLE,) and self.locked;self.locked=False;self.unlocks+=1;self.ret(0,4)
   elif name=='PostMessageW':
    assert args(4)==(0x50000002,0x40a,0x6aa,((self.h&65535)<<16)|(self.word(PROGRESS+4)&65535));self.reported+=1;self.ret(1,16)
   else:raise AssertionError(('unhandled import',hex(slot),name))
   return
  if address==GETROW:
   target,row=args(2);assert ecx==BITMAP and target==self.lbuffer and row<self.h
   y=row if self.view==1 else self.h-1-row;raw=bytearray((x*37+y*19+self.seed)&255 for x in range(self.logical))
   if self.pixel==0 and self.w&7:raw[-1]&=(255<<(8-(self.w&7)))&255
   if self.pixel==2:
    for i in range(0,len(raw),3):raw[i],raw[i+2]=raw[i+2],raw[i]
   m.mem_write(ROW,bytes(raw)+b'\xe7'*(self.stride-self.logical));self.mark('SDK GetRow storage fixture');self.ret(self.stride,8);return
  if address==0x1001bd10:self.mark('diagnostic fixture');self.ret();return
  if address==0x1001a880:assert ecx==BITMAP;self.mark('bitmap destructor fixture');self.ret();return
  if address==0x1002b371:assert args(1)==(BITMAP,);self.frees+=1;self.mark('bitmap free fixture');self.ret();return
  if address==0x1003b010:
   dst,src,n=args(3);assert src==ROW and n<=self.stride and BUFFER<=dst<=BUFFER+self.capacity-n;m.mem_write(dst,bytes(m.mem_read(src,n)));self.mark('bounded memcpy fixture');self.ret(dst);return
  if address==0x10022290:
   if self.cancel_after>=0 and self.word(PROGRESS+4)>=self.cancel_after:m.mem_write(0x1007dde2,b'\1')
   self.mark('message pump cancellation fixture');self.ret();return
  assert any(lo<=address<hi for lo,hi in self.allowed),('unapproved instruction',hex(address))
 def begin(self,pixel,w,h,view,seed,cancel_after):
  self.pixel=pixel;self.w=w;self.h=h;self.view=view;self.seed=seed;self.cancel_after=cancel_after;self.logical=(w+7)//8 if pixel==0 else w*(3 if pixel==2 else 1);self.stride=(self.logical+3)&~3;self.lbuffer=None;self.frees=0;self.locked=False;m=self.mu;m.mem_write(0x10000000,self.image)
  for address,data in self.patches:m.mem_write(address,data)
  self.put(BITMAP,VTABLE);self.put(VTABLE+0xe8,GETROW);self.put(OWNER,BITMAP);self.put(PROGRESS,WINDOW);self.put(PROGRESS+4,0);self.put(PROGRESS+8,h);self.put(WINDOW+0x20,0x50000002);self.put(0x1007a514,pixel);self.put(0x1007a550,7);self.put(0x1007a620,1);self.put(0x1007dbcc,0);self.put(0x1007ed08,0);m.mem_write(0x1007dde2,bytes([int(cancel_after==0)]));self.put(0,0xffffffff)
 def step(self,flags,capacity):
  m=self.mu;self.capacity=capacity;self.locks=self.unlocks=self.reported=0;assert self.word(OWNER)==BITMAP;m.mem_write(BUFFER-16,b'\xa5'*(capacity+32));m.mem_write(DESCRIPTOR,b'\xa5'*26+struct.pack('<3I',flags,capacity,BUFFER if flags&8 else HANDLE));m.mem_write(STACK,struct.pack('<4I',RETURN,OWNER,PROGRESS,DESCRIPTOR));m.reg_write(X.UC_X86_REG_ESP,STACK);m.reg_write(X.UC_X86_REG_EAX,0)
  m.emu_start(0x10020ed0,RETURN,timeout=30000000,count=100000000);assert m.reg_read(X.UC_X86_REG_EIP)==RETURN and m.reg_read(X.UC_X86_REG_ESP)==STACK+4 and self.word(0)==0xffffffff and not self.locked
  rc=m.reg_read(X.UC_X86_REG_EAX)&65535;assert rc in (0,3,6);assert self.word(OWNER)==(BITMAP if not rc else 0) and self.frees==(0 if not rc else 1)
  return struct.pack('<I',rc|(self.word(0x1007dbcc)<<16))+bytes(m.mem_read(DESCRIPTOR,34))+struct.pack('<4I',self.locks,self.unlocks,self.reported,7)+bytes(m.mem_read(BUFFER-16,capacity+32))
def streams():
 result=[]
 for pixel in range(4):
  last=65535 if pixel==0 else 5459 if pixel==2 else 4093
  for width in (1,3,7,8,9,17,last):
   for view in (1,4):
    for ref in (8,16):result.append(dict(pixel=pixel,width=width,height=3,view=view,flags=ref|1,cancel_after=-1))
  for view in (1,4):
   for ref in (8,16):result.append(dict(pixel=pixel,width=3,height=4097,view=view,flags=ref|1,cancel_after=-1))
  for ref in (8,16):
   for owner in (0,2,4,0x80000000):result.append(dict(pixel=pixel,width=17,height=3,view=1,flags=ref|owner,cancel_after=-1))
   for point in (0,1,5,7):result.append(dict(pixel=pixel,width=3,height=7,view=1,flags=ref|1,cancel_after=point))
 assert len(result)==192
 for i,case in enumerate(result):case.update(seed=(i*7+29)&255,capacity=(16384,16389,32768)[i%3])
 return result
def main():
 started=time.monotonic();binary=HERE/'memory-reference.dylib';native=ROOT/'driver_reimplementation/native';r=subprocess.run(['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-DTM_BRIDGE_ONLY','-I'+str(native),*[str(native/(stem+'.c')) for stem in ('twain_core','twain_scan_settings','twain_dib','twain_file')],str(ROOT/'test_twain_memory.c'),'-o',str(binary)],capture_output=True,timeout=60)
 for name in ('stdout','stderr'):(HERE/('memory-compile.'+name)).write_bytes(getattr(r,name))
 assert not r.returncode and not r.stderr;lib=C.CDLL(str(binary));lib.tm_begin.argtypes=[C.c_uint32]*5+[C.c_int32,C.c_uint32];lib.tm_step.argtypes=[C.c_uint32,C.c_uint32,C.c_uint32,C.c_void_p,C.c_uint32];lib.tm_step.restype=C.c_uint32;lib.tm_close.restype=C.c_uint32;original=Original();cases=streams();vectors=bytearray();calls=0
 for i,case in enumerate(cases):
  original.begin(case['pixel'],case['width'],case['height'],case['view'],case['seed'],case['cancel_after']);assert not lib.tm_begin(case['pixel'],case['width'],case['height'],4 if case['pixel']==0 else 5,case['seed'],case['cancel_after'],0);case['calls']=[]
  while True:
   expected=original.step(case['flags'],case['capacity']);wire=(C.c_ubyte*len(expected))();assert lib.tm_step(case['flags'],case['capacity'],0,wire,len(wire))==len(wire);actual=bytes(wire)
   assert actual==expected,('differential mismatch',i,case,next((j for j,(a,b) in enumerate(zip(actual,expected)) if a!=b),None),actual[:54].hex(),expected[:54].hex());case['calls'].append(dict(offset=len(vectors),bytes=len(expected),sha256=hashlib.sha256(expected).hexdigest()));vectors.extend(expected);calls+=1
   if struct.unpack_from('<H',expected)[0]:break
  assert not lib.tm_close();(HERE/'original-progress.json').write_text(json.dumps(dict(streams=i+1,total=len(cases),calls=calls,seconds=time.monotonic()-started))+'\n')
 (HERE/'memory-cases.json').write_text(json.dumps(cases,indent=2)+'\n');(HERE/'original-memory-vectors.bin').write_bytes(vectors)
 audit=dict(source=str(SOURCE.relative_to(ROOT)),sha256=SHA,ranges=[dict(start=hex(lo),end=hex(hi),sha256=hashlib.sha256(original.image[lo-0x10000000:hi-0x10000000]).hexdigest()) for lo,hi in original.allowed],visited_instruction_addresses=len(original.visited));(HERE/'instruction-audit.json').write_text(json.dumps(audit,indent=2)+'\n')
 result=dict(result='PASS-original-MEMORY-row-routine-with-storage-message-and-allocation-fixtures',streams=len(cases),calls=calls,bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),seconds=time.monotonic()-started,fixtures=original.stats,actual_RGB_swap_and_row_selection_executed=True,public_state7_modeled_from_wrapper=True,whole_wrapper_SDK_Cplusplus_OS_not_executed=True,Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
