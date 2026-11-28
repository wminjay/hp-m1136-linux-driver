"""Inspect actual original edit-record get/clear/add behavior for the next step.
Only bounded arrays with preallocated capacity are exercised. Logging and
CRT memset/memmove_s storage are fixtures; no allocation/SDK/OS claim.
"""
from pathlib import Path
import hashlib,json,random,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
class Original:
 def __init__(self):
  self.source=ROOT/'extracted/catalog/English/ScanDriver/M1130.ds';raw=self.source.read_bytes();assert hashlib.sha256(raw).hexdigest()=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253';p=pefile.PE(data=raw);self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x10000000,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(0x10000000,p.get_memory_mapped_image());m.mem_map(0x20000000,0x40000);m.mem_map(0x30000000,4096);m.hook_add(unicorn.UC_HOOK_CODE,self.hook);self.storage_calls=0;self.calls=0
 def ret(self,value=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_ECX,0xc7c7c7c7);m.reg_write(X.UC_X86_REG_EDX,0xd8d8d8d8);m.reg_write(X.UC_X86_REG_ESP,sp+4);m.reg_write(X.UC_X86_REG_EIP,target)
 def hook(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  if a==0x1001bd10:self.ret()
  elif a==0x10039dc2:
   out,capacity,source,n=struct.unpack('<4I',m.mem_read(sp+4,16));assert 0<n==capacity<=32*8 and 0x20020000<=out<source<0x20020100;m.mem_write(out,bytes(m.mem_read(source,n)));self.storage_calls+=1;self.ret()
  elif a==0x1003a6e0:
   out,value,n=struct.unpack('<3I',m.mem_read(sp+4,12));assert not value and 0<n<=32*8 and 0x20020000<=out<0x20020100;m.mem_write(out,bytes(n));self.storage_calls+=1;self.ret(out)
  else:assert any(lo<=a<hi for lo,hi in ((0x10007640,0x10007677),(0x10008450,0x100084e5),(0x10008620,0x10008677),(0x10008110,0x10008261),(0x10001040,0x10001062))),hex(a)
 def call(self,entry,args):
  m=self.mu;sp=0x20008000;m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*(v&0xffffffff for v in args)));m.reg_write(X.UC_X86_REG_ESP,sp);m.reg_write(X.UC_X86_REG_ECX,0x20010000)
  regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
  for r in regs:m.reg_write(r,0x51515151)
  m.emu_start(entry,0x30000000,timeout=1000000,count=100000);assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==sp+4+4*len(args) and all(m.reg_read(r)==0x51515151 for r in regs);self.calls+=1;return struct.unpack('<i',struct.pack('<I',m.reg_read(X.UC_X86_REG_EAX)))[0]
 def run(self,records,kind,value):
  m=self.mu;m.mem_write(0x20010000,struct.pack('<5I',0,0x20020000,len(records),32,0));raw=b''.join(struct.pack('<2i',*v) for v in records);m.mem_write(0x20020000,raw+b'\xa5'*(32*8+32-len(raw)));default=100 if kind==6 else 0;got=self.call(0x10007640,[kind,default]);expected=next((v for k,v in records if k==kind and v!=default),default);assert got==expected
  self.call(0x10008450,[kind]);n=struct.unpack('<I',m.mem_read(0x20010008,4))[0];cleared=list(struct.iter_unpack('<2i',m.mem_read(0x20020000,n*8)));assert cleared==[(k,v) for k,v in records if k!=kind]
  self.call(0x10008620,[kind,value]);n=struct.unpack('<I',m.mem_read(0x20010008,4))[0];added=list(struct.iter_unpack('<2i',m.mem_read(0x20020000,n*8)));assert added==cleared+[(kind,value)] and bytes(m.mem_read(0x20020100,32))==b'\xa5'*32;return dict(records=records,kind=kind,value=value,default=default,get=got,cleared=cleared,added=added)
def main():
 model=Original();rng=random.Random(0x1136ed17);rows=[model.run([(2,0),(2,17),(2,42)],2,51)]
 for _ in range(1000):rows.append(model.run([(rng.randrange(11),rng.choice((0,100,rng.randint(-1000,1000)))) for _ in range(rng.randrange(19))],rng.randrange(11),rng.randint(-1000,1000)))
 raw=(json.dumps(rows,indent=2)+'\n').encode();(HERE/'original-order-cases.json').write_bytes(raw);result=dict(result='PASS-original-bounded-edit-record-get-clear-add-control',cases=len(rows),calls=model.calls,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),storage_fixture_calls=model.storage_calls,get_returns_first_nondefault_matching_value=True,setters_clear_then_append_preserving_other_order=True,preallocated_arrays_only=True,allocation_and_whole_Apply_not_tested=True,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'original-order-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
