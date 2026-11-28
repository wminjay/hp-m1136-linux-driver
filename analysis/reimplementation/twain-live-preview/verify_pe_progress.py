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
  self.bits=bits;self.mode=mode;self.path=HERE/'windows'/('capture-x86' if bits==32 else 'capture-x64')/'m1136_twain_capture_partial.ds';raw=self.path.read_bytes();p=pefile.PE(data=raw);self.sha=hashlib.sha256(raw).hexdigest();self.base=p.OPTIONAL_HEADER.ImageBase;self.data=0x20000000 if bits==32 else 0x1002000000;self.stop=0x30000000 if bits==32 else 0x1200000000;self.handle=0x50000055 if bits==32 else 0x123400000055;self.ptr=bits//8;self.fmt='<I' if bits==32 else '<Q';self.sp=X.UC_X86_REG_ESP if bits==32 else X.UC_X86_REG_RSP;self.ip=X.UC_X86_REG_EIP if bits==32 else X.UC_X86_REG_RIP;self.ax=X.UC_X86_REG_EAX if bits==32 else X.UC_X86_REG_RAX;self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32 if bits==32 else unicorn.UC_MODE_64);m.mem_map(self.base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(self.base,p.get_memory_mapped_image());m.mem_map(self.data,0x200000);m.mem_map(self.stop,0x10000);self.imports={};self.loads=self.gets=self.dsm=self.frees=self.calls=0;self.records=[];self.callback_entry=None;self.worker_done=False;self.in_worker=False;self.thread_closes=0;self.event_closes=0;self.probes=0;self.tags=None;self.dsm_messages=[];self.self_module=self.handle+5;self.module_ref=0;self.module_gets=0;self.module_frees=0;self.pin_entry=None;self.caller_ref=1;self.external_drop_exercised=False;self.parent=self.handle+1;self.cancel_event=self.handle+2;self.thread_handle=self.handle+3;self.dc=self.handle+4;self.gui_module=self.handle+6;self.gui_window=self.handle+7;self.gui_ref=0;self.gui_gets=0;self.gui_frees=0;self.gui_entry=None;self.gui_alive=False;self.gui_pending=None;self.dialog_callbacks=0;self.dialog_probed=False;self.gui_posts=0;self.gui_position=0;self.gui_caption='';self.gui_active=0;self.app_reentries=0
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
 def base_guard(self,m,address,size,_):
  assert self.caller_ref+self.module_ref+self.gui_ref>0,('unmapped module executed',self.bits,hex(address))
  if address in self.imports:
   name=self.imports[address]
   if name=='GetModuleHandleExW':
    flags,entry,out=self.args(3);assert flags&0xffffffff==4 and self.base<=entry<self.base+0x40000 and not self.module_ref;self.module_gets+=1;self.pin_entry=entry
    if self.bits==64:assert entry>0xffffffff and out>0xffffffff
    if self.mode==3:self.ret(0,12)
    else:self.module_ref=1;m.mem_write(out,struct.pack(self.fmt,self.self_module));self.ret(1,12)
   elif name=='GetDC':assert self.args(1)==(0,);self.ret(self.dc,4)
   elif name=='ReleaseDC':assert self.args(2)==(0,self.dc);self.ret(1,8)
   elif name=='GetDeviceCaps':assert self.args(2)==(self.dc,38);self.ret(0,8)
   elif name=='IsWindow':assert self.args(1)==(self.parent,);self.ret(1,4)
   elif name=='CreateEventW':assert self.args(4)==(0,1,0,0);self.ret(0 if self.mode==2 else self.cancel_event,16)
   elif name=='CreateThread':
    security,stack,entry,context,flags,out=self.args(6);assert entry==self.pin_entry and self.module_ref==1;assert not security and stack==0x100000 and self.base<=entry<self.base+0x40000 and not context and not (flags&0xffffffff)
    if self.bits==64:assert entry>0xffffffff and out>0xffffffff
    m.mem_write(out,struct.pack('<I',77));self.callback_entry=entry;self.ret(0 if self.mode==1 else self.thread_handle,24)
   elif name=='WaitForSingleObject':
    handle,ms=self.args(2)
    if handle==self.cancel_event:assert self.in_worker and not ms;self.probes+=1;self.ret(0,8)
    else:assert handle==self.thread_handle and not self.in_worker and ms in (0,5000);self.ret(0 if self.worker_done else 258,8)
   elif name=='CloseHandle':
    handle=self.args(1)[0]
    if handle==self.thread_handle:assert self.worker_done and not self.thread_closes;self.thread_closes+=1
    else:assert handle==self.cancel_event and not self.event_closes;self.event_closes+=1
    self.ret(1,4)
   elif name=='PostMessageW':
    window,message,w,l=self.args(4);assert self.in_worker and window==self.parent and message==0x108a and w and l;self.tags=(w,l);self.ret(1,16)
   elif name=='LoadLibraryW':assert self.string(self.args(1)[0],True)=='TWAIN_32.DLL';self.loads+=1;self.ret(self.handle,4)
   elif name=='GetProcAddress':handle,ptr=self.args(2);assert handle==self.handle and self.string(ptr)=='DSM_Entry';self.gets+=1;self.ret(self.stop+0xf000,8)
   elif name=='FreeLibrary':
    handle=self.args(1)[0]
    if handle==self.self_module:
     assert self.module_ref==1 and self.caller_ref==1 and (self.worker_done or self.mode in (1,2));self.module_frees+=1
     if self.mode==4:self.ret(0,4)
     else:self.module_ref=0;self.ret(1,4)
    else:assert handle==self.handle;self.frees+=1;self.ret(1,4)
   else:raise AssertionError(('unexpected OS/USB import',self.bits,name))
  elif address==self.stop+0xf000:
   source,application,dg,dat,msg,data=self.args(6);assert (dg&0xffffffff,dat&65535,data)==(1,0,0) and msg&65535 in (0x101,0x102) and not self.in_worker
   assert bytes(m.mem_read(source,156))==self.source_identity and bytes(m.mem_read(application,156))==self.application_identity
   if self.bits==64:assert min(source,application)>0xffffffff and m.reg_read(self.sp)%16==8
   self.dsm+=1;self.dsm_messages.append(msg&65535);self.ret(0,24)
 def nested(self,args,entry,kind,result,pop,cdecl=False):
  assert self.gui_pending is None
  m=self.mu;parent_sp=m.reg_read(self.sp);sp=parent_sp-0x400;token=self.stop+0xe100
  self.gui_pending=dict(parent_sp=parent_sp,sp=sp,kind=kind,result=result,pop=pop,args=len(args),cdecl=cdecl)
  if self.bits==32:m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),token,*args))
  else:
   assert sp%16==8;m.mem_write(sp,struct.pack('<Q',token)+bytes(32)+b''.join(struct.pack('<Q',v) for v in args[4:]))
   for reg,value in zip((X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9),args):m.reg_write(reg,value)
  m.reg_write(self.sp,sp);m.reg_write(self.ip,entry)
 def guard(self,m,address,size,userdata):
  if address==self.stop+0xe100:
   pending=self.gui_pending;assert pending is not None
   assert m.reg_read(self.sp)==pending['sp']+(4+(0 if pending.get('cdecl') else 4*pending['args']) if self.bits==32 else 8)
   assert m.reg_read(self.ax)&(65535 if pending['kind']=='application-reentry' else (1<<self.bits)-1)==(1 if pending['kind'] in ('dialog-init','application-reentry') else 0),(pending['kind'],hex(m.reg_read(self.ax)))
   self.calls+=1;self.dialog_callbacks+=pending['kind']!='application-reentry';self.app_reentries+=pending['kind']=='application-reentry';self.records.append(dict(kind=pending['kind'],arguments=pending['args'],return_code=m.reg_read(self.ax)&(65535 if pending['kind']=='application-reentry' else (1<<self.bits)-1)))
   if pending['kind']=='dialog-destroy':self.gui_alive=False
   m.reg_write(self.sp,pending['parent_sp']);self.gui_pending=None
   if pending['kind']=='application-reentry':
    self.nested([self.gui_window,0x110,0,self.gui_init],self.gui_entry,'dialog-init',self.gui_window,20);return
   self.ret(pending['result'],pending['pop']);return
  if address in self.imports:
   name=self.imports[address]
   if name=='GetModuleHandleExW' and not self.gui_gets:
    flags,entry,out=self.args(3);assert flags&0xffffffff==4 and self.base<=entry<self.base+0x40000;self.gui_gets=1;self.gui_ref=1;self.gui_entry=entry
    if self.bits==64:assert entry>0xffffffff and out>0xffffffff
    m.mem_write(out,struct.pack(self.fmt,self.gui_module));self.ret(1,12);return
   if name=='FreeLibrary' and self.args(1)==(self.gui_module,):
    assert self.gui_ref==1 and not self.gui_alive and not self.module_ref;self.gui_ref=0;self.gui_frees+=1;self.ret(1,4);return
   if name=='GetCurrentThreadId':self.ret(77 if self.in_worker else 41,0);return
   if name=='InitCommonControlsEx':
    ptr=self.args(1)[0];assert bytes(m.mem_read(ptr,8))==struct.pack('<II',8,0x20) and self.gui_ref;self.ret(1,4);return
   if name=='CreateDialogIndirectParamW':
    module,template,parent,entry,init=self.args(5);assert module==self.gui_module and parent==self.parent and entry==self.gui_entry and init and not self.gui_alive and self.gui_ref
    assert bytes(m.mem_read(template,22))==struct.pack('<II7H',0x80c000c8,0,3,0,0,226,67,0,0) and self.string(template+22,True)=='Scanning Progress'
    self.gui_alive=True;self.gui_init=init;self.nested([self.data+0x10000,1,3,0x402,0],self.entry,'application-reentry',self.gui_window,20);return
   if name=='SendDlgItemMessageW':
    window,control,msg,w,l=self.args(5);assert self.gui_ref and self.gui_alive and not self.in_worker and window==self.gui_window and control&0xffffffff==1026
    if msg&0xffffffff==0x402:assert not l;self.gui_position=w&0xffffffff
    elif msg&0xffffffff==0x406:assert not w and l==100
    elif msg&0xffffffff==0x409:assert not w and l==0x3cc828
    else:assert msg&0xffffffff==0x2001 and not w and l==0xffffff
    self.ret(0,20);return
   if name=='SetDlgItemTextW':
    window,control,string=self.args(3);assert window==self.gui_window and control&0xffffffff==1027 and self.gui_ref and not self.in_worker;self.gui_caption=self.string(string,True);self.ret(1,12);return
   if name=='ShowWindow':
    window,show=self.args(2);assert window==self.gui_window and show&0xffffffff in (0,1) and self.gui_alive and not self.in_worker;self.ret(0,8);return
   if name=='SetActiveWindow':assert self.args(1)==(self.gui_window,) and self.gui_alive and not self.in_worker;self.gui_active+=1;self.ret(0,4);return
   if name=='PostMessageW' and self.args(4)[0]==self.gui_window:
    window,message,w,l=self.args(4);assert self.in_worker and message&0xffffffff==0x40a and w==0x6aa and not l and self.gui_ref;self.gui_posts+=1;self.ret(1,16);return
   if name=='DestroyWindow':
    assert self.args(1)==(self.gui_window,) and self.gui_alive and not self.in_worker and not self.module_ref
    self.nested([self.gui_window,0x82,0,0],self.gui_entry,'dialog-destroy',1,4);return
  return self.base_guard(m,address,size,userdata)
 def call(self,args,entry=None,cdecl=False):
  m=self.mu;sp=self.data+0x180000+(8 if self.bits==64 else 0);m.mem_write(sp-0x10000,b'\xa5'*0x10100)
  if self.bits==32:
   m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),self.stop,*args));regs=(X.UC_X86_REG_EBX,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI,X.UC_X86_REG_EBP);expected=0x5b5b5b5b
  else:
   m.mem_write(sp,struct.pack('<Q',self.stop)+bytes(32)+b''.join(struct.pack('<Q',value) for value in args[4:]));regs=(X.UC_X86_REG_RBX,X.UC_X86_REG_RSI,X.UC_X86_REG_RDI,X.UC_X86_REG_RBP,X.UC_X86_REG_R12,X.UC_X86_REG_R13,X.UC_X86_REG_R14,X.UC_X86_REG_R15);expected=0x6a6a6a6a5b5b5b5b
   for r,v in zip((X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9),args):m.reg_write(r,v)
  for r in regs:m.reg_write(r,expected)
  if self.bits==64:
   for r in range(X.UC_X86_REG_XMM6,X.UC_X86_REG_XMM15+1):m.reg_write(r,0x6a6a6a6a5b5b5b5b6a6a6a6a5b5b5b5b)
  m.reg_write(self.sp,sp);m.emu_start(entry or self.entry,self.stop,timeout=15000000,count=20000000);assert m.reg_read(self.ip)==self.stop and m.reg_read(self.sp)==sp+(4+(0 if cdecl else 4*len(args)) if self.bits==32 else 8);assert all(m.reg_read(r)==expected for r in regs)
  if self.bits==64:assert all(m.reg_read(r)==0x6a6a6a6a5b5b5b5b6a6a6a6a5b5b5b5b for r in range(X.UC_X86_REG_XMM6,X.UC_X86_REG_XMM15+1))
  assert bytes(m.mem_read(sp-0x10000,16))==b'\xa5'*16 and bytes(m.mem_read(sp+128,16))==b'\xa5'*16;self.calls+=1;rc=m.reg_read(self.ax)&65535;self.records.append(dict(kind=('thread' if entry==self.callback_entry else 'dialog-probe') if entry else 'DS_Entry',arguments=len(args),return_code=rc))
  if entry is None and len(args)==5 and args[1:4]==[1,9,0x502] and not self.dialog_probed:
   self.dialog_probed=True;caller=self.caller_ref;self.caller_ref=0;self.window_only_exercised=not self.module_ref
   assert not self.call([self.gui_window,0x40a,0x6ad,(3<<16)|2],self.gui_entry)
   self.caller_ref=caller
   assert self.gui_position==66 and self.gui_caption=='Processing...' and self.gui_active==1
  return rc
 def run(self):
  m=self.mu;app=self.data+0x10000;identity=self.data+0x11000;out=self.data+0x12000;event=self.data+0x13000;message=self.data+0x14000;ui=self.data+0x15000
  raw=bytearray((29+i*37)&255 for i in range(156));struct.pack_into('<I',raw,0,42);self.application_identity=bytes(raw);m.mem_write(app,bytes(raw));m.mem_write(identity,struct.pack('<I',77)+bytes(152))
  assert not self.call([app,1,3,0x401,identity]);assert not self.call([app,1,3,1,out]);self.source_identity=bytes(m.mem_read(out,156));m.mem_write(app+122,b'changed after open'.ljust(34,b'\0'));m.mem_write(ui,struct.pack('<HH',0,1)+struct.pack(self.fmt,self.parent))
  enabled=self.call([app,1,9,0x502,ui]);assert bytes(m.mem_read(ui+2,2))==bytes(2)
  if self.mode in (1,2,3):
   assert enabled==1 and not self.probes and not self.tags;assert not self.call([app,1,8,1,out]) and struct.unpack('<HH',m.mem_read(out,4))==(23,0)
   assert (self.event_closes,self.thread_closes)==(int(self.mode==1),0);assert not self.call([app,1,3,0x402,0])
  else:
   assert not enabled and self.callback_entry and not self.tags and not self.probes
   assert self.call([app,2,0x101,1,out])==1
   self.caller_ref=0;self.external_drop_exercised=True;assert self.module_ref==1
   self.in_worker=True;assert not self.call([0],self.callback_entry);self.in_worker=False;self.worker_done=True;assert self.tags and self.probes and self.module_ref==1
   self.caller_ref=1
   prefix=struct.pack('<II' if self.bits==32 else '<QI',self.parent,0x108a)
   if self.bits==64:prefix+=bytes(4)
   m.mem_write(message,prefix+struct.pack(self.fmt,self.tags[0])+struct.pack(self.fmt,self.tags[1]));m.mem_write(event-16,b'\xa5'*(32+self.ptr+2));m.mem_write(event,struct.pack('<IH' if self.bits==32 else '<QH',message,0xa55a))
   assert self.call([app,1,2,0x601,event])==5 and self.dsm_messages==[0x101] and (self.thread_closes,self.event_closes)==(1,1)
   assert self.call([app,1,2,0x601,event])==5 and self.dsm_messages==[0x101] and bytes(m.mem_read(event+self.ptr,2))==b'\x5a\xa5'
   assert self.call([app,2,0x104,1,0])==3 and self.dsm_messages==[0x101,0x102];assert not self.call([app,1,8,1,out]) and bytes(m.mem_read(out,4))==bytes(4)
   if self.mode==4:
    assert self.call([app,1,9,0x501,ui])==1 and self.module_ref==1 and self.module_frees==1;assert self.call([app,1,3,0x402,0])==1 and self.module_frees==1
   else:assert not self.call([app,1,9,0x501,ui]) and not self.call([app,1,3,0x402,0]) and not self.module_ref
   assert self.loads==self.gets==self.dsm==self.frees==2
  return dict(callback_with_only_window_reference=self.window_only_exercised,application_reentries_rejected=self.app_reentries,dialog_callbacks=self.dialog_callbacks+1,window_reference_retained=self.gui_ref,window_module_gets=self.gui_gets,window_module_frees=self.gui_frees,window_posts=self.gui_posts,bits=self.bits,mode=self.mode,PE_sha256=self.sha,calls=self.calls,records=self.records,worker_callback_executed=self.mode in (0,4),cancel_event_initially_signalled_fixture=self.mode in (0,4),external_caller_reference_dropped_during_worker=self.external_drop_exercised,counted_module_reference_retained=self.module_ref,module_gets=self.module_gets,module_free_attempts=self.module_frees,created_handles_closed_exactly_once=True,full_width_handles_and_pointer_arguments=True,volatile_import_registers_clobbered=True,callee_integer_and_x64_XMM_registers_preserved=True,stack_and_shadow_space_guards_passed=True,real_USB_imports_called=0,Windows_execution=False)
def main():
 rows=[PE(bits,mode).run() for bits in (32,64) for mode in (0,1,2,3,4)];result=dict(result='PASS-own-bound-x86-x64-modeless-dialog-callback-progress-and-separate-module-guards',rows=rows,total_calls=sum(row['calls'] for row in rows),worker_callbacks=sum(row['worker_callback_executed'] for row in rows),dialog_callbacks=sum(row['dialog_callbacks'] for row in rows),application_reentries_rejected=sum(row['application_reentries_rejected'] for row in rows),Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'PE-progress-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
