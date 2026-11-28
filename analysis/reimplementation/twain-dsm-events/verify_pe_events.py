"""Execute own unbound DS_Entry x86/x64 instructions with synthetic OS/DSM.
Checks real PE calling convention, full-width pointers, identities and reentry
prerequisites; this is CPU emulation, not native Windows acceptance.
"""
from pathlib import Path
import hashlib,json,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
class PE:
 def __init__(self,bits,mode):
  self.bits=bits;self.mode=mode;self.path=HERE/'windows'/('unbound-x86' if bits==32 else 'unbound-x64')/'m1136_twain_partial.ds';raw=self.path.read_bytes();p=pefile.PE(data=raw);self.sha=hashlib.sha256(raw).hexdigest();self.base=p.OPTIONAL_HEADER.ImageBase;self.data=0x20000000 if bits==32 else 0x1002000000;self.stop=0x30000000 if bits==32 else 0x1200000000;self.handle=0x50000055 if bits==32 else 0x123400000055;self.ptr=bits//8;self.fmt='<I' if bits==32 else '<Q';self.sp=X.UC_X86_REG_ESP if bits==32 else X.UC_X86_REG_RSP;self.ip=X.UC_X86_REG_EIP if bits==32 else X.UC_X86_REG_RIP;self.ax=X.UC_X86_REG_EAX if bits==32 else X.UC_X86_REG_RAX;self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32 if bits==32 else unicorn.UC_MODE_64);m.mem_map(self.base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(self.base,p.get_memory_mapped_image());m.mem_map(self.data,0x200000);m.mem_map(self.stop,0x10000);self.imports={};self.loads=self.gets=self.dsm=self.frees=self.calls=0;self.records=[]
  for group in p.DIRECTORY_ENTRY_IMPORT:
   for item in group.imports:
    address=self.stop+0x1000+16*len(self.imports);self.imports[address]=item.name.decode() if item.name else '#'+str(item.ordinal);m.mem_write(item.address,struct.pack(self.fmt,address))
  self.entry=self.base+next(s.address for s in p.DIRECTORY_ENTRY_EXPORT.symbols if s.name==b'DS_Entry');m.hook_add(unicorn.UC_HOOK_CODE,self.guard);m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80)
 def args(self,n):
  m=self.mu;sp=m.reg_read(self.sp)
  if self.bits==32:return struct.unpack('<'+'I'*n,m.mem_read(sp+4,4*n))
  head=[m.reg_read(r) for r in (X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9)];return tuple(head[:n]+[struct.unpack('<Q',m.mem_read(sp+40+i*8,8))[0] for i in range(max(0,n-4))])
 def ret(self,value,pop):
  m=self.mu;sp=m.reg_read(self.sp);target=struct.unpack(self.fmt,m.mem_read(sp,self.ptr))[0]
  regs=(X.UC_X86_REG_ECX,X.UC_X86_REG_EDX) if self.bits==32 else (X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9,X.UC_X86_REG_R10,X.UC_X86_REG_R11)
  for r in regs:m.reg_write(r,0xc7c7c7c7 if self.bits==32 else 0xc7c7c7c7d8d8d8d8)
  if self.bits==64:
   for r in range(X.UC_X86_REG_XMM0,X.UC_X86_REG_XMM5+1):m.reg_write(r,0xc7c7c7c7d8d8d8d8c7c7c7c7d8d8d8d8)
  m.reg_write(self.ax,value);m.reg_write(self.sp,sp+self.ptr+(pop if self.bits==32 else 0));m.reg_write(self.ip,target)
 def string(self,address,wide=False):
  raw=[]
  for i in range(64):
   b=bytes(self.mu.mem_read(address+i*(2 if wide else 1),2 if wide else 1))
   if b==bytes(len(b)):return b''.join(raw).decode('utf-16le' if wide else 'ascii')
   raw.append(b)
  raise AssertionError('unterminated string')
 def guard(self,m,address,size,_):
  if address in self.imports:
   name=self.imports[address]
   if name=='LoadLibraryW':assert self.string(self.args(1)[0],True)=='TWAIN_32.DLL';self.loads+=1;self.ret(0 if self.mode==1 else self.handle,4)
   elif name=='GetProcAddress':h,p=self.args(2);assert h==self.handle and self.string(p)=='DSM_Entry';self.gets+=1;self.ret(0 if self.mode==2 else self.stop+0xf000,8)
   elif name=='FreeLibrary':assert self.args(1)==(self.handle,);self.frees+=1;self.ret(1,4)
   else:raise AssertionError(('unexpected OS import',self.bits,name))
  elif address==self.stop+0xf000:
   src,dst,dg,dat,msg,data=self.args(6);assert (dg&0xffffffff,dat&65535,msg&65535,data)==(1,0,0x101,0);assert bytes(m.mem_read(src,156))==self.source_identity and bytes(m.mem_read(dst,156))==self.application_identity
   if self.bits==64:assert min(src,dst)>0xffffffff and m.reg_read(self.sp)%16==8
   self.dsm+=1;self.ret(1 if self.mode==3 else 0,24)
 def call(self,args):
  m=self.mu;sp=self.data+0x180000+(8 if self.bits==64 else 0);m.mem_write(sp-0x10000,b'\xa5'*0x10080)
  if self.bits==32:
   m.mem_write(sp,struct.pack('<6I',self.stop,*args));regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI,X.UC_X86_REG_EBP);expected=0x5b5b5b5b
  else:
   m.mem_write(sp,struct.pack('<Q',self.stop)+bytes(32)+struct.pack('<Q',args[4]));regs=(X.UC_X86_REG_RBX,X.UC_X86_REG_RSI,X.UC_X86_REG_RDI,X.UC_X86_REG_RBP,X.UC_X86_REG_R12,X.UC_X86_REG_R13,X.UC_X86_REG_R14,X.UC_X86_REG_R15);expected=0x6a6a6a6a5b5b5b5b
   for r,v in zip((X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9),args):m.reg_write(r,v)
  for r in regs:m.reg_write(r,expected)
  if self.bits==64:
   for r in range(X.UC_X86_REG_XMM6,X.UC_X86_REG_XMM15+1):m.reg_write(r,0x6a6a6a6a5b5b5b5b6a6a6a6a5b5b5b5b)
  m.reg_write(self.sp,sp);m.emu_start(self.entry,self.stop,timeout=3000000,count=2000000);assert m.reg_read(self.ip)==self.stop and m.reg_read(self.sp)==sp+(24 if self.bits==32 else 8);assert all(m.reg_read(r)==expected for r in regs)
  if self.bits==64:assert all(m.reg_read(r)==0x6a6a6a6a5b5b5b5b6a6a6a6a5b5b5b5b for r in range(X.UC_X86_REG_XMM6,X.UC_X86_REG_XMM15+1))
  assert bytes(m.mem_read(sp-0x10000,16))==b'\xa5'*16 and bytes(m.mem_read(sp+64,16))==b'\xa5'*16;self.calls+=1;rc=m.reg_read(self.ax)&65535;self.records.append(dict(dg=args[1],dat=args[2],msg=args[3],return_code=rc));return rc
 def run(self):
  m=self.mu;app=self.data+0x10000;identity=self.data+0x11000;out=self.data+0x12000;event=self.data+0x13000;message=self.data+0x14000
  raw=bytearray((29+i*37)&255 for i in range(156));struct.pack_into('<I',raw,0,42);self.application_identity=bytes(raw);m.mem_write(app,bytes(raw));m.mem_write(identity,struct.pack('<I',77)+bytes(152));assert self.call([app,1,3,0x401,identity])==0;assert self.call([app,1,3,1,out])==0;self.source_identity=bytes(m.mem_read(out,156));assert struct.unpack_from('<I',self.source_identity)[0]==77
  m.mem_write(app+122,b'changed after open'.ljust(34,b'\0'));assert self.call([app,1,1,1,0])==1
  for i in range(2):
   m.mem_write(message,struct.pack('<II' if self.bits==32 else '<QI',self.handle,0x108a));m.mem_write(event-16,b'\xa5'*(32+self.ptr+2));m.mem_write(event,struct.pack('<IH' if self.bits==32 else '<QH',message,0xa55a));assert self.call([app,99,65535,0x601,event])==5;assert bytes(m.mem_read(event+self.ptr,2))==b'\x5a\xa5' and bytes(m.mem_read(event-16,16))+bytes(m.mem_read(event+self.ptr+2,16))==b'\xa5'*32
  assert (self.loads,self.gets,self.dsm,self.frees)==(2,0 if self.mode==1 else 2,2 if self.mode in (0,3) else 0,0 if self.mode==1 else 2)
  assert self.call([app,1,8,1,out])==0 and struct.unpack('<HH',m.mem_read(out,4))==(10,0);assert self.call([app,1,5,1,out])==0 and bytes(m.mem_read(out,6))==bytes(6)
  previous=(self.loads,self.gets,self.dsm,self.frees);m.mem_write(message,struct.pack('<II' if self.bits==32 else '<QI',self.handle,0x8136));m.mem_write(event,struct.pack('<IH' if self.bits==32 else '<QH',message,0xa55a));assert self.call([app,1,2,0x601,event])==5 and bytes(m.mem_read(event+self.ptr,2))==b'\x5a\xa5' and (self.loads,self.gets,self.dsm,self.frees)==previous;assert self.call([app,1,3,0x402,0])==0
  return dict(bits=self.bits,mode=self.mode,PE_sha256=self.sha,public_calls=self.calls,loads=self.loads,gets=self.gets,DSM_calls=self.dsm,frees=self.frees,records=self.records,full_width_handles_and_identity_pointers=True,callee_integer_and_x64_XMM_registers_preserved=True,shadow_space_alignment_and_stack_guards_passed=True,volatile_import_registers_clobbered=True,condition_and_TWMessage_preserved=True)
def main():
 rows=[PE(bits,mode).run() for bits in (32,64) for mode in range(4)];result=dict(result='PASS-own-x86-x64-DS_Entry-DSM-calling-conventions-and-full-width-metadata-with-import-fixtures',rows=rows,public_calls=sum(r['public_calls'] for r in rows),Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'PE-event-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
