"""Execute original x86 progress arithmetic and indicator handlers, no OS/UI."""
from pathlib import Path
import ctypes as C,hashlib,json,random,runpy,struct,subprocess
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
def sha(b):return hashlib.sha256(b).hexdigest()
def dump(name,x):(HERE/name).write_text(json.dumps(x,indent=2)+'\n')
def dialog(raw):
 o=0
 def value(fmt):
  nonlocal o
  x=struct.unpack_from('<'+fmt,raw,o);o+=struct.calcsize('<'+fmt);return x[0] if len(x)==1 else x
 def name():
  first=value('H')
  if first==65535:return dict(ordinal=value('H'))
  words=[]
  while first:words.append(first);first=value('H')
  return struct.pack('<'+'H'*len(words),*words).decode('utf-16le')
 ext=raw[2:4]==b'\xff\xff'
 if ext:version,signature,help,exstyle,style,n,x,y,w,h=value('HHIIIHhhhh')
 else:style,exstyle,n,x,y,w,h=value('IIHhhhh')
 result=dict(style=style,exstyle=exstyle,rect=[x,y,w,h],menu=name(),window_class=name(),title=name(),controls=[])
 if style&0x40:
  result['font_size']=value('H')
  if ext:result['font_attributes']=value('HBB')
  result['font']=name()
 for _ in range(n):
  o=(o+3)&~3
  if ext:help,ex,st,x,y,w,h,i=value('IIIhhhhI')
  else:st,ex,x,y,w,h,i=value('IIhhhhH')
  item=dict(id=i,style=st,exstyle=ex,rect=[x,y,w,h],window_class=name(),text=name());extra=value('H');o+=max(0,extra-2);result['controls'].append(item)
 return result
class Progress:
 def __init__(self,raw):
  pe=pefile.PE(data=raw);self.mu=mu=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);self.base=pe.OPTIONAL_HEADER.ImageBase
  mu.mem_map(self.base,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);mu.mem_write(self.base,pe.get_memory_mapped_image());mu.mem_map(0x20000000,0x20000);mu.mem_map(0x30000000,0x1000);self.imports={};self.calls=0;self.substitutions={}
  for g in pe.DIRECTORY_ENTRY_IMPORT:
   for s in g.imports:
    if s.name in (b'IsWindow',b'SendMessageW',b'SetActiveWindow'):
     address=0x30000100+16*len(self.imports);self.imports[address]=s.name;mu.mem_write(s.address,struct.pack('<I',address))
  assert set(self.imports.values())=={b'IsWindow',b'SendMessageW',b'SetActiveWindow'};mu.hook_add(unicorn.UC_HOOK_CODE,self.hook)
 def word(self,a):return struct.unpack('<I',self.mu.mem_read(a,4))[0]
 def returned(self,eax=0,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);m.reg_write(X.UC_X86_REG_EAX,eax);m.reg_write(X.UC_X86_REG_EIP,self.word(sp));m.reg_write(X.UC_X86_REG_ESP,sp+4+pop)
 def hook(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  if a in self.imports:
   name=self.imports[a].decode();self.substitutions[name]=self.substitutions.get(name,0)+1
   if name=='IsWindow':assert self.word(sp+4)==0x50000003;self.returned(1,4)
   elif name=='SendMessageW':
    args=struct.unpack('<4I',m.mem_read(sp+4,16));assert args[0]==0x50000004 and args[1]==0x402 and args[3]==0;self.position=args[2];self.returned(0,16)
   else:assert self.word(sp+4)==0x50000003;self.active+=1;self.returned(0,4)
  elif a==0x1000b120:
   assert m.reg_read(X.UC_X86_REG_ECX)==0x20010000 and self.word(sp+4)==1;self.phase=self.word(sp+8);self.returned(0,8)
  elif a==0x1002e449:self.returned(0,4)
  else:assert 0x1000b200<=a<0x1000b29b,hex(a)
 def run(self,phase,packed):
  m=self.mu;self.position=None;self.phase=None;self.active=0;m.mem_write(0x20010020,struct.pack('<I',0x50000003));m.mem_write(0x20010098,struct.pack('<I',0x50000004));m.reg_write(X.UC_X86_REG_ECX,0x20010000);m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.mem_write(0x20008000,struct.pack('<III',0x30000000,phase,packed));m.emu_start(0x1000b200,0x30000000,timeout=1000000,count=500)
  assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==0x2000800c and self.phase==phase and self.active==1
  self.calls+=1;return self.position,m.reg_read(X.UC_X86_REG_EAX)
def compile_library(name,test,extra=(),flags=()):
 n=ROOT/'driver_reimplementation/native';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared',*flags,'-I'+str(n),*[str(n/(s+'.c')) for s in ('twain_core','twain_scan_settings','twain_dib','twain_file',*extra)],str(ROOT/test),'-o',str(HERE/name)]
 r=subprocess.run(args,capture_output=True,timeout=60)
 for k in ('stdout','stderr'):(HERE/(name+'.'+k)).write_bytes(getattr(r,k))
 assert not r.returncode and not r.stderr,r.stderr.decode();return C.CDLL(str(HERE/name))
def main():
 names=['driver_reimplementation/native/'+n for n in runpy.run_path(str(ROOT/'tools/build_capture_win32.py'))['SOURCES']]+['test_twain_progress.c','test_twain_cap_negotiation.c'];pins={n:sha((ROOT/n).read_bytes()) for n in names}
 source='extracted/catalog/English/ScanDriver/M1130.ds';raw=(ROOT/source).read_bytes();assert sha(raw)=='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253';pe=pefile.PE(data=raw);resources={}
 for arch,path in [('x86',source),('x64','extracted/catalog/English/ScanDriver/x64/M1130.ds')]:
  data=(ROOT/path).read_bytes();p=pefile.PE(data=data);items={};strings={}
  for entry in p.DIRECTORY_ENTRY_RESOURCE.entries:
   if entry.id==5:
    for item in entry.directory.entries:
     if item.id in (1001,1019):
      for language in item.directory.entries:
       d=language.data.struct;b=p.get_data(d.OffsetToData,d.Size);items[str(item.id)]=dict(bytes=len(b),sha256=sha(b),language=language.id,**dialog(b))
   if entry.id==6:
    for block in entry.directory.entries:
     for language in block.directory.entries:
      d=language.data.struct;b=p.get_data(d.OffsetToData,d.Size);offset=0
      for i in range(16):
       length=struct.unpack_from('<H',b,offset)[0];offset+=2;text=b[offset:offset+2*length].decode('utf-16le');offset+=2*length;ident=(block.id-1)*16+i
       if ident in (0x6aa,0x6ad,0x7e6):strings[str(ident)]=text
  resources[arch]=dict(path=path,bytes=len(data),sha256=sha(data),dialogs=items,strings=strings)
 assert resources['x86']['dialogs']['1019']['rect']==[0,0,226,67];assert {k:v for k,v in resources['x86']['dialogs']['1019'].items() if k not in ('sha256','bytes')}=={k:v for k,v in resources['x64']['dialogs']['1019'].items() if k not in ('sha256','bytes')};dump('original-dialogs.json',resources)
 lib=compile_library('progress-reference.dylib','test_twain_progress.c',('twain_progress_win32',),('-DSW_TEST_API','-pthread'));lib.tp_progress_reference.argtypes=[C.c_uint32,C.c_uint32,C.c_void_p];lib.tp_progress_reference.restype=C.c_int
 original=Progress(raw);rng=random.Random(0x1136b200);pairs=[(0,0),(1,0),(100,0),(65535,0),(1,3),(2,3),(7,7),(65535,1),(65535,65535),(0,65535)]+[(rng.randrange(65536),rng.randrange(65536)) for _ in range(150)];cases=[];vectors=bytearray()
 for i,(current,total) in enumerate(pairs):
  phase=(0x6aa,0x6ad,0x7e6,65535)[i%4];packed=(total<<16)|current;position,rc=original.run(phase,packed);out=(C.c_ubyte*72)();assert not lib.tp_progress_reference(phase,packed,out);expected=struct.pack('<II',position,rc)+resources['x86']['strings'].get(str(phase),'').encode().ljust(64,b'\0');assert bytes(out)==expected,(i,bytes(out).hex(),expected.hex());cases.append(dict(phase=phase,packed=packed,offset=len(vectors),sha256=sha(expected)));vectors.extend(expected)
 assert not lib.tp_progress_reference_close();(HERE/'original-progress-vectors.bin').write_bytes(vectors);dump('progress-cases.json',cases)
 caplib=compile_library('indicators-reference.dylib','test_twain_cap_negotiation.c');caplib.cap_neg_step.argtypes=[C.c_uint16]*3+[C.c_void_p,C.c_void_p];caplib.cap_neg_step.restype=C.c_uint32
 Old=runpy.run_path(str(HERE.parent/'twain-cap-negotiation/verify_original.py'))['Original']
 class Indicators(Old):
  def guard(self,m,a,size,userdata):
   if a in self.imports and self.imports[a]==b'GlobalLock' and not self.word(m.reg_read(X.UC_X86_REG_ESP)+4):self.mark('GlobalLock-null');self.returned(0,4)
   else:super().guard(m,a,size,userdata)
 obj=Indicators();obj.allowed=[*obj.allowed,[0x10028520,0x10028532]];obj.open();caplib.cap_neg_open();actions=[(1,5,b''),(2,5,b''),(3,5,b'')]
 for item in (0,1,2,65536,0x80000000,0xffffffff):
  for kind in (0,1,4,6,7,65535):actions.extend([(6,5,struct.pack('<HI',kind,item)),(2,5,b''),(3,5,b'')])
 actions.extend([(6,4,struct.pack('<HIIIH',4,1,0,0,0)),(2,5,b''),(6,5,b''),(2,5,b''),(7,5,b''),(2,5,b'')]);cap_cases=[];cap_vectors=bytearray()
 for msg,preferred,data in actions:
  expected,descriptor,state=obj.step(0x100b,msg,preferred,data);out=(C.c_ubyte*64)();inp=C.create_string_buffer(data) if data else None;got=caplib.cap_neg_step(0x100b,msg,preferred,inp,out);body=struct.pack('<I',got)+bytes(out);wanted=struct.pack('<I',expected)+descriptor;assert body==wanted,(msg,preferred,data.hex(),body.hex(),wanted.hex());cap_cases.append(dict(msg=msg,container=preferred,input=data.hex(),offset=len(cap_vectors),sha256=sha(body)));cap_vectors.extend(body)
 (HERE/'original-indicator-vectors.bin').write_bytes(cap_vectors);dump('indicator-cases.json',cap_cases)
 pseudocode=(ROOT/'analysis/full-driver/decompiled/M1130.ds-14c-da1d5d74d3/pseudocode.c').read_text();addresses=['1000ae40','1000af40','1000afe0','1000b2a0','100222f0','100223f0','100227c0','100228b0','100231b0'];selected='Static recovered pseudocode, no original MFC or OS execution.\n'
 for address in addresses:
  start=pseudocode.index('/* Address: '+address+' ');end=pseudocode.find('/* Address:',start+10);selected+=pseudocode[start:end if end!=-1 else len(pseudocode)]
 (HERE/'original-ui-review.txt').write_text(selected)
 result=dict(result='PASS-original-x86-progress-message-arithmetic-focus-request-and-indicator-handlers',source=source,bytes=len(raw),sha256=sha(raw),progress_message_handler='1000b200..1000b29b',progress_cases=len(cases),progress_bytes=len(vectors),progress_sha256=sha(vectors),indicator_operations=len(cap_cases),indicator_bytes=len(cap_vectors),indicator_sha256=sha(cap_vectors),progress_substitutions=original.substitutions,indicator_substitutions=obj.substitutions,original_MFC_dialog_or_window_executed=False,Windows_execution=False,USB_executed=False,driver_complete=False,static_review_sha256=sha(selected.encode()),limits=['Native Windows focus, placement, accessibility and visual behavior remain unaccepted.','MFC caption loader, CWnd::FromHandle, window validity and messaging are fixtures.','Complete settings, preview and SDK progress phases remain open.'])
 assert all(sha((ROOT/n).read_bytes())==h for n,h in pins.items());dump('reference-source-pins.json',pins)
 dump('original-results.json',result);print(json.dumps(result,indent=2))
if __name__=='__main__':main()
