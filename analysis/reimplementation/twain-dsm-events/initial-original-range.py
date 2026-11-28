"""Acquired x86 DS event dispatch and x86/x64 DSM notification instructions.
MFC ambient/dialog processing, diagnostics and OS/DSM calls are explicit fixtures.
"""
from pathlib import Path
import ctypes as C,hashlib,json,struct,subprocess,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCES=[('extracted/catalog/English/ScanDriver/M1130.ds','da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'),('extracted/catalog/English/ScanDriver/x64/M1130.ds','bac884d28f902e67ee4a6b0064c13691c270c739ea9fc1c771bffcbf5525f4e2')]
def identity(seed,value):
 raw=bytearray((seed+i*37)&255 for i in range(156));struct.pack_into('<I',raw,0,value);return bytes(raw)
class Original:
 def __init__(self,bits):
  self.bits=bits;path,sha=SOURCES[bits==64];raw=(ROOT/path).read_bytes();assert hashlib.sha256(raw).hexdigest()==sha;p=pefile.PE(data=raw);self.base=p.OPTIONAL_HEADER.ImageBase;self.image=p.get_memory_mapped_image();self.size=(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095;self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32 if bits==32 else unicorn.UC_MODE_64);m.mem_map(self.base,self.size);m.mem_map(0x20000000,0x40000);m.mem_map(0x30000000,0x10000);self.imports={};self.patches=[];self.stats={};self.visited=set();self.calls=0
  for group in p.DIRECTORY_ENTRY_IMPORT:
   for item in group.imports:
    address=0x30001000+16*len(self.imports);self.imports[address]=item.name.decode() if item.name else '#'+str(item.ordinal);self.patches.append((item.address,struct.pack('<I' if bits==32 else '<Q',address)))
  if bits==32:self.state,self.cc,self.close,self.src,self.app=0x1007a550,0x1007dbcc,0x1007dff3,0x1007dab0,0x1007da10;self.ready,self.closing=0x10022d40,0x10022de0;self.allowed=[(0x1001f1c0,0x1001f9b0),(0x10022d40,0x10022dd1),(0x10022de0,0x10022e8e)]
  else:self.state,self.cc,self.close,self.src,self.app=0x1800a5770,None,0x1800a9d0b,0x1800a9780,0x1800a96e0;self.ready,self.closing=0x18002f570,0x18002f640;self.allowed=[(0x18002f570,0x18002f640),(0x18002f640,0x18002f718)]
  self.spreg=X.UC_X86_REG_ESP if bits==32 else X.UC_X86_REG_RSP;self.axreg=X.UC_X86_REG_EAX if bits==32 else X.UC_X86_REG_RAX;self.ipreg=X.UC_X86_REG_EIP if bits==32 else X.UC_X86_REG_RIP;m.hook_add(unicorn.UC_HOOK_CODE,self.guard);m.hook_add(unicorn.UC_HOOK_MEM_WRITE,self.write_guard)
 def u32(self,a):return struct.unpack('<I',self.mu.mem_read(a,4))[0]
 def step(self,value):self.sequence=self.sequence*10+value
 def mark(self,name):self.stats[name]=self.stats.get(name,0)+1
 def args(self,n):
  sp=self.mu.reg_read(self.spreg)
  if self.bits==32:return struct.unpack('<'+'I'*n,self.mu.mem_read(sp+4,n*4))
  regs=[self.mu.reg_read(r) for r in (X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9)];return tuple(regs[:n]+[struct.unpack('<Q',self.mu.mem_read(sp+40+i*8,8))[0] for i in range(max(0,n-4))])
 def ret(self,value=0,pop=0):
  m=self.mu;sp=m.reg_read(self.spreg);size=self.bits//8;target=struct.unpack('<I' if size==4 else '<Q',m.mem_read(sp,size))[0];m.reg_write(self.axreg,value);m.reg_write(self.spreg,sp+size+(pop if self.bits==32 else 0));m.reg_write(self.ipreg,target)
 def write_guard(self,m,access,address,size,value,_):
  if self.bits==64 and self.base<=address<self.base+self.size:assert self.state<=address and address+size<=self.state+4 or address==self.close and size==1,('unmodeled x64 global write',hex(address),size)
 def string(self,address,wide=False):
  out=[]
  for i in range(64):
   value=bytes(self.mu.mem_read(address+i*(2 if wide else 1),2 if wide else 1))
   if value==bytes(len(value)):return b''.join(out).decode('utf-16le' if wide else 'ascii')
   out.append(value)
  raise AssertionError('unterminated fixture name')
 def guard(self,m,address,size,_):
  self.visited.add(address)
  if address in self.imports:
   name=self.imports[address];self.mark(name+' fixture')
   if name=='LoadLibraryW':assert self.string(self.args(1)[0],True)=='TWAIN_32.DLL';self.loads+=1;self.step(3);self.ret(0 if self.case[11] else self.handle,4)
   elif name=='GetProcAddress':module,nameptr=self.args(2);assert module==self.handle and self.string(nameptr)=='DSM_Entry';self.gets+=1;self.step(4);self.ret(0 if self.case[12] else 0x3000f000,8)
   elif name=='FreeLibrary':assert self.args(1)==(self.handle,);self.frees+=1;self.step(6);self.ret(1,4)
   else:raise AssertionError(('unexpected import',name,hex(address)))
   return
  if address==0x3000f000:
   src,dst,dg,dat,msg,data=self.args(6);assert (src,dst,dg,dat,msg,data)==(self.src,self.app,1,0,0x101 if not self.case[0] else self.case[14],0);self.dsm+=1;self.step(5);self.src_id=self.u32(src);self.dst_id=self.u32(dst);self.notify_message=msg;self.identity_ok=int(bytes(m.mem_read(src,156))==identity(53,77) and bytes(m.mem_read(dst,156))==identity(29,42));assert self.identity_ok;self.mark('DSM_Entry synchronous fixture');self.ret(self.case[13],24);return
  if self.bits==32:
   if address==0x1002b21a:self.mark('MFC ambient fixture');self.ret(0x20019000);return
   if address==0x100325d7:out=m.reg_read(X.UC_X86_REG_ECX);m.mem_write(out,bytes(8));self.mark('MFC no-state-switch fixture');self.ret(out,4);return
   if address==0x100119c0:assert m.reg_read(X.UC_X86_REG_ECX)==0x20015000 and self.args(1)==(0x20012000,);self.settings+=1;self.step(1);self.mark('settings dialog processing fixture');self.ret(self.case[9],4);return
   if address==0x100223f0:assert self.args(1)==(0x20012000,);self.progress+=1;self.step(2);self.mark('progress dialog processing fixture');self.ret(self.case[10]);return
   if address in (0x1001bd10,0x10028740,0x100285b0,0x10028560,0x100283c0,0x10028300):self.mark('diagnostic fixture');self.ret();return
  elif address==0x180026220:self.mark('diagnostic fixture');self.ret();return
  assert any(lo<=address<hi for lo,hi in self.allowed),('unapproved original instruction',self.bits,hex(address))
 def run(self,case):
  self.case=case;self.loads=self.gets=self.dsm=self.frees=self.settings=self.progress=self.sequence=self.src_id=self.dst_id=self.notify_message=self.identity_ok=0;m=self.mu;m.mem_write(self.base,self.image)
  for address,data in self.patches:m.mem_write(address,data)
  m.mem_write(self.state,struct.pack('<I',case[1]));m.mem_write(self.close,bytes([case[15]]));m.mem_write(self.src,identity(53,77));m.mem_write(self.app,identity(29,42));self.handle=0x50000055 if self.bits==32 else 0x123400000055
  if self.cc:m.mem_write(self.cc,struct.pack('<H',case[2]))
  m.mem_write(0x20010000,identity(29,43 if case[7] else 42));m.mem_write(0x20011000,b'\xa5'*64);fmt='<IH' if self.bits==32 else '<QH';m.mem_write(0x20011010,struct.pack(fmt,0x20012000,case[4]));m.mem_write(0x20012000,struct.pack('<II' if self.bits==32 else '<QI',self.handle,case[3]))
  stack=0x20008000 if self.bits==32 else 0x20008008
  if self.bits==32:
   m.mem_write(0x1007ed08,struct.pack('<I',0x20015000 if case[8] else 0));args=[0x30000000,0x20010000,case[5],case[6],0x601,0x20011010] if not case[0] else [0x30000000];m.mem_write(stack,struct.pack('<'+'I'*len(args),*args));start=0x1001f1c0 if not case[0] else self.ready if case[14]==0x101 else self.closing;regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI,X.UC_X86_REG_EBP)
  else:
   assert case[0];m.mem_write(stack,struct.pack('<Q',0x30000000)+bytes(56));start=self.ready if case[14]==0x101 else self.closing;regs=(X.UC_X86_REG_RBX,X.UC_X86_REG_RSI,X.UC_X86_REG_RDI,X.UC_X86_REG_RBP,X.UC_X86_REG_R12,X.UC_X86_REG_R13,X.UC_X86_REG_R14,X.UC_X86_REG_R15)
  for r in regs:m.reg_write(r,0x5b5b5b5b if self.bits==32 else 0x6a6a6a6a5b5b5b5b)
  m.reg_write(self.spreg,stack);m.emu_start(start,0x30000000,timeout=1000000,count=20000);assert m.reg_read(self.ipreg)==0x30000000 and m.reg_read(self.spreg)==stack+self.bits//8+(20 if self.bits==32 and not case[0] else 0);assert all(m.reg_read(r)==(0x5b5b5b5b if self.bits==32 else 0x6a6a6a6a5b5b5b5b) for r in regs);self.calls+=1
  rc=m.reg_read(self.axreg)&65535 if not case[0] else 0;cc=struct.unpack('<H',m.mem_read(self.cc,2))[0] if self.cc else case[2];twmsg=struct.unpack('<H',m.mem_read(0x20011010+self.bits//8,2))[0];words=[rc,cc,self.u32(self.state),twmsg,m.mem_read(self.close,1)[0],self.loads,self.gets,self.dsm,self.frees,self.settings,self.progress,self.sequence,self.src_id,self.dst_id,self.notify_message,self.identity_ok,42];guards=bytes(m.mem_read(0x20011000,16))+bytes(m.mem_read(0x20011010+self.bits//8+2,16));assert guards==b'\xa5'*32;return struct.pack('<17I',*words)+guards
def notifications():
 out=[]
 for state in (4,5,6,7):
  for msg in (0x101,0x102):
   for closed in (0,1):
    for load,proc,rc in ((1,0,0),(0,1,0),(0,0,0),(0,0,1),(0,0,6)):out.append([1,state,29,0x100,0xa55a,1,2,0,0,0,0,load,proc,rc,msg,closed])
 return out
def cases():
 out=[]
 for state in (4,5,6,7):
  for dg,dat in ((1,2),(2,0x101),(99,65535)):
   for msg in (0x108a,0x8136,0x100):
    for present,consumes in ((0,0),(1,0),(1,1)):
     for progress in (0,1):
      for load,proc,rc in (((1,0,0),(0,1,0),(0,0,0),(0,0,1),(0,0,6)) if msg==0x108a else ((0,0,0),)):out.append([0,state,29,msg,0xa55a,dg,dat,0,present,consumes,progress,load,proc,rc,0x101,0])
    out.append([0,state,29,msg,0xffff,dg,dat,1,1,1,1,0,0,0,0x101,0])
 return out+notifications()
def main():
 begin=time.monotonic();native=ROOT/'driver_reimplementation/native';binary=HERE/'events-reference.dylib';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-DSW_TEST_API','-DTE_BRIDGE_ONLY','-I'+str(native),*[str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file','twain_events_win32')],str(ROOT/'test_twain_events.c'),'-o',str(binary)];r=subprocess.run(args,capture_output=True,timeout=60)
 for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr;lib=C.CDLL(str(binary));lib.te_reference.argtypes=[C.c_void_p,C.c_void_p];results=[];audits=[]
 for bits,inputs in ((32,cases()),(64,notifications())):
  original=Original(bits);vectors=bytearray();records=[]
  for i,case in enumerate(inputs):
   expected=original.run(case);inp=(C.c_uint32*16)(*case);out=(C.c_ubyte*100)();assert not lib.te_reference(inp,out);assert bytes(out)==expected,('mismatch',bits,i,case,list(struct.unpack('<25I',bytes(out))),list(struct.unpack('<25I',expected)));records.append(dict(input=case,offset=len(vectors),bytes=len(expected),sha256=hashlib.sha256(expected).hexdigest()));vectors.extend(expected)
  (HERE/('events-cases-'+str(bits)+'.json')).write_text(json.dumps(records,indent=2)+'\n');(HERE/('original-events-'+str(bits)+'.bin')).write_bytes(vectors);results.append(dict(bits=bits,cases=len(records),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),original_calls=original.calls,fixtures=original.stats));audits.append(dict(bits=bits,source=SOURCES[bits==64][0],sha256=SOURCES[bits==64][1],visited_instruction_addresses=len(original.visited),ranges=[dict(start=hex(lo),end=hex(hi),sha256=hashlib.sha256(original.image[lo-original.base:hi-original.base]).hexdigest()) for lo,hi in original.allowed]))
 (HERE/'instruction-audits-original.json').write_text(json.dumps(audits,indent=2)+'\n');result=dict(result='PASS-acquired-x86-event-dispatch-and-x86-x64-DSM-notifications-with-MFC-dialog-OS-fixtures',architectures=results,seconds=time.monotonic()-begin,actual_DSM_load_symbol_call_free_branches_executed=True,actual_dialog_focus_navigation_executed=False,original_acquisition_or_UI_executed=False,Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
