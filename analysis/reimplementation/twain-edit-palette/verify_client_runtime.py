"""Run the new freestanding x86 diagnostic-client memset object code only."""
from pathlib import Path
import hashlib,json,struct
import unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
def main():
 path=HERE/'windows/unbound-x86/client.obj';raw=path.read_bytes();machine,sections=struct.unpack_from('<HH',raw);symptr,count=struct.unpack_from('<II',raw,8);optional=struct.unpack_from('<H',raw,16)[0];strings=symptr+18*count;symbols=[];i=0
 while i<count:
  p=symptr+18*i;name=raw[p:p+8]
  if name[:4]==bytes(4):start=strings+struct.unpack_from('<I',name,4)[0];name=raw[start:raw.index(0,start)]
  else:name=name.rstrip(b'\0')
  value,section=struct.unpack_from('<Ih',raw,p+8);storage,aux=raw[p+16:p+18];symbols.append((name,value,section,storage));i+=1+aux
 entry=next(s for s in symbols if s[0]==b'_memset');_,start,section,_=entry;header=20+optional+(section-1)*40;size,offset,relptr=struct.unpack_from('<III',raw,header+16);nrel=struct.unpack_from('<H',raw,header+32)[0];end=min([s[1] for s in symbols if s[2]==section and s[1]>start and s[3]==2]+[size]);code=raw[offset:offset+size]
 for i in range(nrel):assert not start<=struct.unpack_from('<I',raw,relptr+10*i)[0]<end
 assert machine==0x14c;m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(0x1000000,(size+4095)&~4095);m.mem_write(0x1000000,code);m.mem_map(0x2000000,0x10000);m.mem_map(0x2100000,0x10000);m.mem_map(0x3000000,4096);cases=0
 for n in (0,1,2,3,4,15,16,31,32,155,156,260,1024,4096):
  for value in (0,0x123,-1):
   sp=0x2108000;target=0x2000020;m.reg_write(X.UC_X86_REG_ESP,sp);m.mem_write(sp,struct.pack('<4I',0x3000000,target,value&0xffffffff,n));m.mem_write(0x2000000,bytes([0xa5])*(n+64));saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI)
   for j,reg in enumerate(saved):m.reg_write(reg,0x12345600+j)
   m.reg_write(X.UC_X86_REG_EFLAGS,2);m.emu_start(0x1000000+start,0x3000000,timeout=1000000,count=100000)
   assert m.reg_read(X.UC_X86_REG_EIP)==0x3000000 and m.reg_read(X.UC_X86_REG_EAX)==target and m.reg_read(X.UC_X86_REG_ESP)==sp+4
   assert bytes(m.mem_read(0x2000000,n+64))==bytes([0xa5])*32+bytes([value&255])*n+bytes([0xa5])*32
   for j,reg in enumerate(saved):assert m.reg_read(reg)==0x12345600+j
   cases+=1
 result=dict(result='PASS-freestanding-x86-client-memory-helper-CPU',cases=cases,object_sha256=hashlib.sha256(raw).hexdigest(),function=b'_memset'.decode(),function_bytes=end-start,relocations_in_function=0,CPU_emulation=True,Windows_execution=False,driver_complete=False);(HERE/'client-runtime-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result))
if __name__=='__main__':main()
