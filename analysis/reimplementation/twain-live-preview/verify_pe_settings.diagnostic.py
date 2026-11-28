"""Current native settings/paint/worker callback instructions with OS fixtures.
Acquisition and release are explicit private-function fixtures (no USB). All
UI preparation, image ownership, DIB, transfer and window instructions execute.
"""
from pathlib import Path
import gc,hashlib,importlib.util,json,struct,sys
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
spec=importlib.util.spec_from_file_location('settings_pe_base',HERE/'verify_pe_progress.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
sys.path.insert(0,str(HERE.parent/'twain-orientation'))
from original_pixels import Original as OrientationOracle
from original_selection import Original as SelectionOracle
orientation_oracle=OrientationOracle();selection_oracle=SelectionOracle();fixture_source=(b'\x60\x40',b'abcdef',b'abcdefghijklmnopqr',bytes(range(6)))
fixture_pixels={(pixel,flag):orientation_oracle.frame(fixture_source[pixel],3,2,pixel,flag) for pixel in range(4) for flag in range(8)}
class PE(base.PE):
 def __init__(self,bits,pixel,flow,orientation=0):
  super().__init__(bits,0);self.dialog_probed=True;self.pixel=pixel;self.flow=flow;self.main_module=self.handle+8;self.main_window=self.handle+9;self.pane=self.handle+10;self.draw_dc=self.handle+11;self.brush=self.handle+12;self.heap=self.handle+13
  self.main_ref=self.main_gets=self.main_frees=self.main_callbacks=self.paint_calls=self.rejected=self.acquired=self.released=self.total_closed=0;self.main_alive=False;self.main_entry=None;self.commands=[];self.timer=0;self.action=0;self.owned={};self.cursor=self.data+0x50000;self.dib=None;self.labels={}
  self.pane_entry=None;self.pane_id=self.pane_data=self.pane_installed=self.pane_removed=self.capture=self.pane_calls=self.focus_rects=0
  self.target_orientation=orientation;self.display_orientation=0;self.keep_ratio=0;self.live_source=None;self.edit_brightness=1000;self.edit_contrast=0;self.reference_name='ui-live-0-2-'+('bw','gray','rgb','indexed')[pixel];self.edit_rounds=0;self.layout=next(r for r in json.loads((HERE/'source-layouts.json').read_bytes()) if r['arch']==('x86' if bits==32 else 'x64'));self.palette_attaches=0;self.orientation_offset=next(r['orientation_offset'] for r in json.loads((HERE/'source-layouts.json').read_bytes()) if r['arch']==('x86' if bits==32 else 'x64'))
  symbols={}
  for line in (self.path.parent/'private-symbols.map').read_text().splitlines():
   fields=line.split()
   if len(fields)>=3 and fields[1].lstrip('_') in ('capture_win32_acquire','capture_win32_release','tw_source_attach_palette','tw_source_set_scan_orientation'):symbols[fields[1].lstrip('_')]=int(fields[2],16)
  assert len(symbols)==4;self.acquire_address=symbols['capture_win32_acquire'];self.release_address=symbols['capture_win32_release'];self.attach_address=symbols['tw_source_attach_palette'];self.set_orientation_address=symbols['tw_source_set_scan_orientation']
 def guard(self,m,address,size,userdata):
  if address==self.stop+0xe100 and self.gui_pending and self.gui_pending['kind'].startswith('main-'):
   p=self.gui_pending;assert m.reg_read(self.sp)==p['sp']+(4+(0 if p.get('cdecl') else 4*p['args']) if self.bits==32 else 8);kind=p['kind'];expected=1 if kind in ('main-init','main-source-reentry') else 0
   mask=65535 if kind in ('main-source-reentry','main-palette-attach') else (1<<self.bits)-1
   assert m.reg_read(self.ax)&mask==expected,(kind,hex(m.reg_read(self.ax)));self.calls+=1;self.main_callbacks+=kind not in ('main-source-reentry','main-palette-attach');self.rejected+=kind=='main-source-reentry';self.palette_attaches+=kind=='main-palette-attach'
   if kind=='main-destroy':self.main_alive=False
   self.records.append(dict(kind=kind,arguments=p['args'],return_code=expected));m.reg_write(self.sp,p['parent_sp']);self.gui_pending=None
   if kind=='main-pane-destroy':
    assert not self.pane_installed and not self.capture;self.nested([self.main_window,0x82,0,0],self.main_entry,'main-destroy',1,4);return
   self.ret(p['result'],p['pop']);return
  if address==self.acquire_address:
   snapshot,page=self.args(2);assert self.in_worker and self.module_ref and snapshot!=page;flag=struct.unpack('<H',m.mem_read(snapshot+self.orientation_offset,2))[0];assert flag==(0 if self.action==1 else self.target_orientation);self.acquired+=1;actual_pixel=(1 if self.pixel<=1 else 2) if self.action==1 else self.pixel;assert struct.unpack('<H',m.mem_read(snapshot+self.layout['profile_offset'],2))[0]==actual_pixel
   if self.action==1:assert not struct.unpack('<h',m.mem_read(snapshot+self.layout['brightness_offset'],2))[0] and not struct.unpack('<i',m.mem_read(snapshot+self.layout['contrast_offset'],4))[0]
   packed=((b'\x7e\x7f\x80\0\xff\x7e' if self.pixel==0 else b'abcdef') if actual_pixel==1 else b'abcdefghijklmnopqr') if self.action==1 else fixture_pixels[self.pixel,flag];w,h=(2,3) if flag&1 else (3,2);line=(w+7)//8 if actual_pixel==0 else w*(3 if actual_pixel==2 else 1);stride=4 if actual_pixel==0 else line;raw=b''.join(packed[y*line:(y+1)*line]+bytes(stride-line) for y in range(h));source=self.data+0x19000;m.mem_write(source,raw)
   dpi=150 if self.action==1 else 300;fmt='<II6IH2x' if self.bits==32 else '<QQ6IH6x';m.mem_write(page,struct.pack(fmt,source,self.data+0x1a000,len(raw),w,h,stride,dpi,dpi,actual_pixel))
   if actual_pixel==3:
    palette=self.data+0x28000;m.mem_write(palette,struct.pack('<I',6)+b''.join(bytes([99+3*i,98+3*i,97+3*i,0]) for i in range(6))+bytes(4*250));self.nested([snapshot,page,palette],self.attach_address,'main-palette-attach',0,0,cdecl=True);return
   self.ret(0,0);return
  if address==self.set_orientation_address:self.live_source=self.args(2)[0]
  if address==self.release_address:
   snapshot,page=self.args(2);assert not self.in_worker and not self.module_ref==0 and struct.unpack(self.fmt,m.mem_read(page,self.ptr))[0]==self.data+0x19000;self.released+=1;self.ret(0,0);return
  if address in self.imports:
   name=self.imports[address]
   if name=='GetModuleHandleExW' and not self.main_gets:
    flags,entry,out=self.args(3);assert flags==4 and entry>self.base;self.main_gets=self.main_ref=1;self.main_entry=entry;m.mem_write(out,struct.pack(self.fmt,self.main_module));self.ret(1,12);return
   if name=='FreeLibrary' and self.args(1)==(self.main_module,):
    assert self.main_ref==1 and not self.main_alive and not self.gui_ref and not self.module_ref and not self.owned;self.main_ref=0;self.main_frees+=1;self.ret(1,4);return
   if name=='CreateDialogIndirectParamW':
    module,template,parent,entry,init=self.args(5)
    if module==self.main_module:
     assert parent==self.parent and entry==self.main_entry and bytes(m.mem_read(template,18))==struct.pack('<II5H',0x80c800c8,0,33,0,0,457,369);self.main_alive=True;self.nested([self.main_window,0x110,0,init],entry,'main-init',self.main_window,20);return
    saved=self.parent;self.parent=self.main_window;super().guard(m,address,size,userdata);self.parent=saved;return
   if name=='GetDlgItem':assert self.args(2)==(self.main_window,1019);self.ret(self.pane,8);return
   if name=='SetWindowSubclass':
    window,self.pane_entry,self.pane_id,self.pane_data=self.args(4);assert window==self.pane and self.pane_id==0x1136 and self.pane_data>self.base and self.pane_entry>self.base and self.main_ref and not self.pane_installed;self.pane_installed=1;self.ret(1,16);return
   if name=='RemoveWindowSubclass':assert self.args(3)==(self.pane,self.pane_entry,self.pane_id) and self.main_ref and self.pane_installed;self.pane_installed=0;self.pane_removed+=1;self.ret(1,12);return
   if name=='DefSubclassProc':assert self.args(4)[0]==self.pane and self.main_ref;self.ret(0,16);return
   if name=='SetFocus':assert self.args(1)==(self.pane,);self.ret(0,4);return
   if name=='GetCapture':self.ret(self.capture,0);return
   if name=='SetCapture':
    assert self.args(1)==(self.pane,) and self.main_ref;old=self.capture;self.capture=self.pane;self.nested([self.data+0x10000,1,3,0x402,0],self.entry,'main-source-reentry',old,4);return
   if name=='ReleaseCapture':assert self.capture==self.pane and self.main_ref;self.capture=0;self.ret(1,0);return
   if name=='LoadCursorW':assert self.args(2)[0]==0 and self.args(2)[1] in (32512,32642,32643,32644,32645,32649);self.ret(self.handle+15,8);return
   if name=='SetCursor':assert self.args(1)==(self.handle+15,);self.ret(0,4);return
   if name=='DrawFocusRect':
    dc,rect=self.args(2);assert dc==self.draw_dc and self.main_ref;self.last_tracker=struct.unpack('<4i',m.mem_read(rect,16));self.focus_rects+=1;self.ret(1,8);return
   if name=='GetClientRect':window,out=self.args(2);assert window==self.pane;m.mem_write(out,struct.pack('<4i',0,0,34,26));self.ret(1,8);return
   if name=='GetKeyState':assert self.args(1)[0] in (0xa2,0xa3);self.ret(0,4);return
   if name=='SetTimer':assert self.args(4)==(self.main_window,0x72be,400,0);self.timer=0x72be;self.ret(self.timer,16);return
   if name=='KillTimer':assert self.args(2)==(self.main_window,0x72be);self.timer=0;self.ret(1,8);return
   if name=='ShowWindow' and self.args(2)[0]==self.main_window:assert self.main_alive and self.args(2)[1] in (0,1);self.ret(0,8);return
   if name=='EnableWindow':assert self.args(2)[0]==self.main_window and self.args(2)[1] in (0,1);self.ret(1,8);return
   if name=='SendDlgItemMessageW' and self.args(5)[0]==self.main_window:
    window,ident,msg,w,l=self.args(5)
    if ident==1123:assert msg in (0xf0,0xf1);self.keep_ratio=w if msg==0xf1 else self.keep_ratio;self.ret(self.keep_ratio if msg==0xf0 else 0,20);return
    if ident in (1101,1102,1103,1104):assert msg in (0xf0,0xf1);self.ret(int(ident=={2:1101,1:1102,0:1103,3:1104}[self.pixel]) if msg==0xf0 else 0,20)
    else:
     assert ident in (1016,1014) and msg in (0x143,0x147,0x14e)
     if msg==0x143:assert self.string(l,True)
     self.ret(4 if ident==1016 and msg==0x147 else 1 if ident==1014 and msg==0x147 and self.pixel==3 else 0,20)
    return
   if name=='SetDlgItemInt':assert self.args(4)[0]==self.main_window and self.args(4)[1] in (1025,1026) and self.args(4)[3]==1;self.ret(1,16);return
   if name=='GetDlgItemInt':
    window,ident,out,sign=self.args(4);assert window==self.main_window and ident in (1025,1026) and sign==1;m.mem_write(out,struct.pack('<I',1));self.ret((self.edit_brightness if ident==1025 else self.edit_contrast)&0xffffffff,16);return
   if name=='SetDlgItemTextW' and self.args(3)[0]==self.main_window:window,ident,string=self.args(3);assert ident in (1012,1110,1111,1112,1113);self.labels[ident]=self.string(string,True);self.ret(1,12);return
   if name=='GetDlgItemTextW':
    window,ident,out,n=self.args(4);assert window==self.main_window and ident in (1110,1111,1112,1113) and n==32;raw=self.labels[ident].encode('utf-16le');assert len(raw)<2*n;m.mem_write(out,raw+bytes(2));self.ret(len(raw)//2,16);return
   if name=='PostMessageW':
    window,msg,w,l=self.args(4)
    if window==self.parent and msg in (0x108b,0x108c,0x108d,0x108e,0x108f):assert not self.in_worker;self.commands.append((msg,w,l));self.ret(1,16);return
    if window==self.gui_window:assert msg==0x40a;self.gui_posts+=1;self.ret(1,16);return
   if name=='GetProcessHeap':self.ret(self.heap,0);return
   if name=='HeapAlloc':
    heap,flags,n=self.args(3);assert heap==self.heap and not flags and 0<n<200000;out=self.cursor;self.cursor+=(n+31)&~15;self.owned[out]=n;m.mem_write(out,b'\xa5'*n);self.ret(out,12);return
   if name=='HeapFree':
    heap,flags,ptr=self.args(3);assert heap==self.heap and not flags and ptr in self.owned;del self.owned[ptr];self.ret(1,12);return
   if name=='InvalidateRect':assert self.args(3)==(self.pane,0,1) and self.main_alive;self.ret(1,12);return
   if name=='GetStockObject':assert self.args(1)[0] in (2,4);self.ret(self.brush+(self.args(1)[0]==4),4);return
   if name=='FillRect':
    dc,area,brush=self.args(3);rect=struct.unpack('<4i',m.mem_read(area,16));assert dc==self.draw_dc and ((brush==self.brush and rect==(0,0,34,26)) or (brush==self.brush+1 and rect[2]-rect[0]==rect[3]-rect[1]==8));self.ret(1,12);return
   if name=='StretchDIBits':
    args=list(self.args(13))
    for i in (*range(1,9),11,12):args[i]&=0xffffffff
    dc,x,y,w,h,sx,sy,sw,sh,pixels,info,usage,rop=args;ew,eh=(16,24) if self.display_orientation&1 else (32,21);assert dc==self.draw_dc and (x,y,w,h,sx,sy,sw,sh,usage,rop)==((34-ew)//2,(26-eh)//2,ew,eh,0,0,ew,eh,0,0xcc0020) and info in self.owned and not self.module_ref and not self.in_worker and self.main_ref and self.gui_ref,(self.bits,self.pixel,self.args(13),self.owned,self.module_ref,self.main_ref,self.gui_ref)
    raw=bytes(m.mem_read(info,self.owned[info]));header=40+4*struct.unpack_from('<I',raw,32)[0];expected=(HERE/'images'/(self.reference_name+'.stdout')).read_bytes()
    if raw!=expected:
     (HERE/f'PE-settings-mismatch-{self.bits}-{self.pixel}-{self.reference_name}.dib').write_bytes(raw)
     raise AssertionError((self.bits,self.pixel,self.reference_name,hashlib.sha256(raw).hexdigest(),hashlib.sha256(expected).hexdigest(),len(raw),len(expected),next((i for i,(a,b) in enumerate(zip(raw,expected)) if a!=b),None),self.edit_brightness,self.edit_contrast))
    assert pixels==info+header;self.dib=raw;self.paint_calls+=1
    self.nested([self.data+0x10000,1,3,0x402,0],self.entry,'main-source-reentry',h,52);return
   if name=='PeekMessageW':assert self.args(5)[1]==self.gui_window;self.ret(0,20);return
   if name=='DestroyWindow' and self.args(1)==(self.main_window,):assert not self.module_ref and not self.gui_ref and self.main_alive;self.nested([self.pane,0x82,0,0,self.pane_id,self.pane_data],self.pane_entry,'main-pane-destroy',1,4);return
  super().guard(m,address,size,userdata)
 def message(self,code,w,l):
  m=self.mu;address=self.data+0x14000;event=self.data+0x13000;prefix=struct.pack('<II' if self.bits==32 else '<QI',self.parent,code)+(bytes(4) if self.bits==64 else b'');m.mem_write(address,prefix+struct.pack(self.fmt,w)+struct.pack(self.fmt,l));m.mem_write(event,struct.pack(self.fmt,address)+struct.pack('<H',0xa55a));assert self.call([self.data+0x10000,1,2,0x601,event])==5 and bytes(m.mem_read(event+self.ptr,2))==b'\x5a\xa5'
 def dispatch(self):
  code,w,l=self.commands.pop(0);self.action=code-0x108a;self.message(code,w,l)
 def worker(self):
  assert self.callback_entry and self.module_ref and not self.worker_done;self.in_worker=True;assert not self.call([0],self.callback_entry);self.in_worker=False;self.worker_done=True;self.message(0x108a,*self.tags)
 def selection(self):
  assert self.last_tracker==(2,3,32,22) and self.pane_installed
  if self.bits==64:assert self.pane_data>0xffffffff
  def pane(msg,w=0,x=0,y=0):
   self.caller_ref=0;assert not self.call([self.pane,msg,w,(x&65535)|((y&65535)<<16),self.pane_id,self.pane_data],self.pane_entry);self.caller_ref=1;self.pane_calls+=1
  pane(0x201,1,31,21);assert self.capture==self.pane;pane(0x200,1,25,20);assert len(self.commands)==1;self.dispatch();assert [self.labels[i] for i in range(1110,1114)]==['0.000','0.000','0.016','0.012']
  pane(0x100,0x1b);assert not self.capture and len(self.commands)==1;self.dispatch();assert [self.labels[i] for i in range(1110,1114)]==['0.000','0.000','8.500','11.690']
  pane(0x201,1,31,21);pane(0x200,1,25,20);pane(0x202,0,25,20);self.dispatch();assert not self.capture and [self.labels[i] for i in range(1112,1114)]==['0.016','0.012']
  pane(0x201,1,16,11);pane(0x200,1,19,12);pane(0x202,0,19,12);self.dispatch();assert [self.labels[i] for i in range(1110,1114)]==['0.002','0.001','0.016','0.012']
 def paint(self):
  draw=self.data+0x1b000;fmt='<5I2I4iI' if self.bits==32 else '<5I4x2Q4iQ';self.mu.mem_write(draw,struct.pack(fmt,5,1019,0,0,0,self.pane,self.draw_dc,0,0,34,26,0));self.caller_ref=0;assert self.call([self.main_window,0x2b,1019,draw],self.main_entry)==1;self.caller_ref=1
 def pane_message(self,msg,w=0,x=0,y=0):
  self.caller_ref=0;assert not self.call([self.pane,msg,w,(x&65535)|((y&65535)<<16),self.pane_id,self.pane_data],self.pane_entry);self.caller_ref=1;self.pane_calls+=1
 def aspect(self):
  self.paint();prior=list(self.last_tracker);self.keep_ratio=1;assert self.call([self.main_window,0x111,1123,self.main_window],self.main_entry)==1
  candidate=prior[:];candidate[2]-=4;candidate[3]-=1;expected=selection_oracle.constrained([2,3,32,22],[4,2],2,candidate,(prior[2]-prior[0])/(prior[3]-prior[1]))
  x,y=prior[2]-1,prior[3]-1;self.pane_message(0x201,1,x,y);self.pane_message(0x200,1,x-4,y-1);self.paint();assert list(self.last_tracker)==expected;self.pane_message(0x202,0,x-4,y-1);self.dispatch()
 def orient(self):
  if self.target_orientation&4:assert self.call([self.main_window,0x111,1122,self.main_window],self.main_entry)==1
  for _ in range(self.target_orientation&3):assert self.call([self.main_window,0x111,1121,self.main_window],self.main_entry)==1
  self.display_orientation=self.target_orientation;self.reference_name=f'ui-{self.pixel}-{self.display_orientation}'
  if self.target_orientation:assert len(self.commands)==1;self.dispatch()
  assert self.live_source and struct.unpack('<H',self.mu.mem_read(self.live_source+self.orientation_offset,2))[0]==self.target_orientation
  self.paint()
 def edit(self,b,c,reference):
  self.edit_brightness=b;self.edit_contrast=c;self.reference_name=reference
  for ident in (1025,1026):assert self.call([self.main_window,0x111,ident|0x300<<16,self.main_window],self.main_entry)==1
  assert len(self.commands)==1;self.dispatch();self.paint();assert not self.module_ref and self.acquired==1 and len(self.owned)==2;self.edit_rounds+=1
 def run(self):
  m=self.mu;app=self.data+0x10000;identity=self.data+0x11000;out=self.data+0x12000;ui=self.data+0x15000;raw=bytearray((29+i*37)&255 for i in range(156));struct.pack_into('<I',raw,0,42);self.application_identity=bytes(raw);m.mem_write(app,bytes(raw));m.mem_write(identity,struct.pack('<I',77)+bytes(152));assert not self.call([app,1,3,0x401,identity]) and not self.call([app,1,3,1,out]);self.source_identity=bytes(m.mem_read(out,156));m.mem_write(ui,struct.pack('<HH',1,1)+struct.pack(self.fmt,self.parent));assert not self.call([app,1,9,0x502,ui]) and self.main_ref and self.gui_ref and not self.callback_entry and self.timer==0x72be
  assert self.call([self.main_window,0x113,0x72be,0],self.main_entry)==1 and len(self.commands)==1;self.dispatch();assert self.module_ref;self.worker();assert not self.module_ref and self.released==1 and not self.dsm_messages and len(self.owned)==2 and self.labels[1012]=='Preview ready';assert self.call([app,2,0x101,1,out])==1
  self.paint();assert self.dib and self.rejected==1
  self.edit(0,0,f'ui-{self.pixel}-0');self.selection();self.aspect();self.orient();self.edit(37,683,'ui-live-'+str(self.display_orientation)+'-0-'+('bw','gray','rgb','indexed')[self.pixel]);self.edit(0,0,f'ui-{self.pixel}-{self.display_orientation}')
  if self.flow=='final':
   assert self.call([self.main_window,0x111,1003,self.main_window],self.main_entry)==1;self.total_closed+=self.thread_closes+self.event_closes;self.thread_closes=self.event_closes=0;self.worker_done=False;self.dispatch();self.worker();assert self.dsm_messages==[0x101] and self.module_ref and not self.owned
   assert not self.call([app,2,0x101,1,out]);transfer=self.data+0x1c000;buffer=self.data+0x20000;m.mem_write(buffer,b'\xa5'*16384);m.mem_write(transfer,bytes(26)+struct.pack('<II',9,16384)+struct.pack(self.fmt,buffer));assert self.call([app,2,0x103,1,transfer])==6
   w,h=(2,3) if self.target_orientation&1 else (3,2);logical=(w+7)//8 if self.pixel==0 else w*(3 if self.pixel==2 else 1);stride=((logical+3)//4)*4;actual=b''.join(bytes(m.mem_read(buffer+y*stride,logical)) for y in range(h));assert actual==fixture_pixels[self.pixel,self.target_orientation]
   assert not self.call([app,1,5,0x701,out]) and self.dsm_messages==[0x101,0x102] and not self.module_ref and self.released==2
  else:
   assert self.call([self.main_window,0x10,0,0],self.main_entry)==1;self.dispatch();assert self.dsm_messages==[0x102] and not self.module_ref
  assert not self.call([app,1,9,0x501,ui]) and not self.call([app,1,3,0x402,0]) and not self.main_ref and not self.gui_ref and not self.owned;self.total_closed+=self.thread_closes+self.event_closes
  assert self.pane_removed==1 and not self.pane_installed and not self.capture
  return dict(bits=self.bits,pixel=self.pixel,orientation=self.target_orientation,flow=self.flow,live_edit_rounds=self.edit_rounds,raw_preview_profile_and_neutral_edits_checked=True,calls=self.calls,main_callbacks=self.main_callbacks,paint_calls=self.paint_calls,reentries_rejected=self.rejected,pane_callbacks=self.pane_calls,subclass_removed=self.pane_removed,palette_attachments=self.palette_attaches,worker_orientation_snapshot_checked=True,constrained_mouse_result_matches_original=True,acquisition_fixtures=self.acquired,release_fixtures=self.released,thread_and_event_closes=self.total_closed,main_module_gets=self.main_gets,main_module_frees=self.main_frees,progress_module_gets=self.gui_gets,progress_module_frees=self.gui_frees,worker_module_gets=self.module_gets,worker_module_frees=self.module_frees,preview_bytes=len(self.dib),preview_sha256=hashlib.sha256(self.dib).hexdigest(),PE_sha256=self.sha,caller_reference_dropped_during_paint=True,worker_reference_absent_during_paint=True,full_width_handles_and_callback_arguments=True,nonvolatile_registers_and_stack_guards_passed=True,acquisition_and_release_are_fixtures=True,real_USB_calls=0,Windows_execution=False)
def main():
 rows=[]
 for bits in (32,64):
  for pixel,flag,flow in [(p,f,'final') for p in range(4) for f in range(8)]+[(2,0,'cancel'),(2,7,'cancel')]:
   pe=PE(bits,pixel,flow,flag);rows.append(pe.run());del pe;gc.collect()
 result=dict(result='PASS-current-raw-preview-live-edit-and-native-callback-ABI-instructions',rows=rows,calls=sum(r['calls'] for r in rows),paint_calls=sum(r['paint_calls'] for r in rows),pane_calls=sum(r['pane_callbacks'] for r in rows),reentries_rejected=sum(r['reentries_rejected'] for r in rows),Windows_execution=False,physical_scan=False,driver_complete=False);(HERE/'PE-settings-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k!='rows'}))
if __name__=='__main__':main()
