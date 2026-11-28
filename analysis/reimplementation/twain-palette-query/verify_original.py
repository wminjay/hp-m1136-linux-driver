"""Execute acquired DS_Entry/palette selection/conversion; no OS PE loading.
MFC ambient state, diagnostic formatting and allocated preview metadata/GetColors
are explicit fixtures. Cache contents are caller-chosen synthetic inputs.
InitializePalette, SDK color quantization, GDI, preview UI and pixels are not run.
"""
from pathlib import Path
import ctypes as C,hashlib,json,struct,subprocess,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
SOURCE='extracted/catalog/English/ScanDriver/M1130.ds';SHA='da1d5d74d3bde07df85f4fe6792520712b8414766aed06e982914663d4671253'
SLOTS=[0x1007d0f8,0x1007ccf0,0x1007d500,0x1007c8e8]
class Original:
 def __init__(self):
  raw=(ROOT/SOURCE).read_bytes();assert hashlib.sha256(raw).hexdigest()==SHA;p=pefile.PE(data=raw);self.image=p.get_memory_mapped_image();self.base=p.OPTIONAL_HEADER.ImageBase
  self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32);m.mem_map(self.base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(self.base,self.image);m.mem_map(0x20000000,0x40000);m.mem_map(0x30000000,0x1000)
  self.stats={};self.calls=0;m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def ret(self,value=0,pop=0):
  m=self.mu;sp=m.reg_read(X.UC_X86_REG_ESP);target=struct.unpack('<I',m.mem_read(sp,4))[0];m.reg_write(X.UC_X86_REG_ESP,sp+4+pop);m.reg_write(X.UC_X86_REG_EAX,value);m.reg_write(X.UC_X86_REG_EIP,target)
 def mark(self,n):self.stats[n]=self.stats.get(n,0)+1
 def guard(self,m,a,size,_):
  sp=m.reg_read(X.UC_X86_REG_ESP)
  if a==0x1002b21a:self.mark('MFC-ambient-module-state-fixture');self.ret(0x20019000)
  elif a==0x100325d7:
   out=m.reg_read(X.UC_X86_REG_ECX);m.mem_write(out,bytes(8));self.mark('MFC-no-state-switch-fixture');self.ret(out,4)
  elif a in (0x1001bd10,0x10028740,0x100285b0,0x10028560,0x100283c0,0x10028300,0x10023ec0):self.mark('diagnostic-formatting-fixture');self.ret()
  elif a==0x30000100:
   assert m.reg_read(X.UC_X86_REG_ECX)==0x1007e048;self.mark('preview-IsAllocated-fixture');self.ret(self.allocated)
  elif a==0x30000110:
   assert m.reg_read(X.UC_X86_REG_ECX)==0x1007e048;self.mark('preview-GetBitsPerPixel-fixture');self.ret(self.bits)
  elif a==0x30000120:
   start,count,out=struct.unpack('<3I',m.mem_read(sp+4,12));assert (start,count,m.reg_read(X.UC_X86_REG_ECX))==(0,256,0x1007e048)
   m.mem_write(out,self.palette);self.mark('preview-GetColors-complete-snapshot-fixture');self.ret(1,12)
  else:assert 0x100097a0<=a<0x10009919 or 0x1001f1c0<=a<0x1001f9b0,hex(a)
 def run(self,case):
  state,selector,self.allocated,self.bits,msg,foreign,seed,zero=case;m=self.mu;m.mem_write(self.base,self.image)
  m.mem_write(0x10055318,struct.pack('<2I',0x30000100,0x30000110));m.mem_write(0x1007e048,struct.pack('<I',0x20018000));m.mem_write(0x200180e4,struct.pack('<I',0x30000120))
  m.mem_write(0x1007a550,struct.pack('<I',state));m.mem_write(0x1007dbc4,struct.pack('<I',selector));m.mem_write(0x1007da10,struct.pack('<I',42));m.mem_write(0x1007dbcc,struct.pack('<H',29))
  for slot,va in enumerate(SLOTS):m.mem_write(va,bytes(1028) if zero else bytes((seed+slot*61+i*29+i//7)&255 for i in range(1028)))
  self.palette=bytes((seed+i*(17+c*14)+c*53)&255 for i in range(256) for c in range(4));m.mem_write(0x20010000,struct.pack('<I',43 if foreign else 42));m.mem_write(0x20011000,b'\xa5'*1060)
  stack=0x20008000;m.mem_write(stack,struct.pack('<6I',0x30000000,0x20010000,2,0x10a,msg,0x20011010));m.reg_write(X.UC_X86_REG_ESP,stack)
  for r in (X.UC_X86_REG_EBX,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI,X.UC_X86_REG_EBP):m.reg_write(r,0x5b5b5b5b)
  m.emu_start(0x1001f1c0,0x30000000,timeout=1000000,count=12000);self.calls+=1
  assert m.reg_read(X.UC_X86_REG_EIP)==0x30000000 and m.reg_read(X.UC_X86_REG_ESP)==stack+24
  assert all(m.reg_read(r)==0x5b5b5b5b for r in (X.UC_X86_REG_EBX,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI,X.UC_X86_REG_EBP))
  rc=m.reg_read(X.UC_X86_REG_EAX)&65535;cc=struct.unpack('<H',m.mem_read(0x1007dbcc,2))[0];body=bytes(m.mem_read(0x20011000,1060))+b''.join(bytes(m.mem_read(a,1028)) for a in SLOTS)
  assert body[:16]==body[1044:1060]==b'\xa5'*16
  return rc|(cc<<16),body

def cases():
 out=[];states=list(range(10))+[65535];selectors=[0,1001,1002,1003,1004,1005,0xffffffff];previews=[(0,0),(0,8),(1,1),(1,8),(1,24),(2,8)]
 for state in states:
  for selector in selectors:
   for allocated,bits in previews:out.append([state,selector,allocated,bits,1,0,(state*13+selector*7+bits)&255,0])
 for state in states:
  for msg in (0,2,3,6,7,8,65535):
   for allocated,bits in [(0,0),(1,8)]:out.append([state,1002,allocated,bits,msg,0,(state+msg)&255,0])
 for state in states:
  for allocated,bits in [(0,0),(1,8)]:out.append([state,1002,allocated,bits,1,1,197,0])
 for state in (4,5,6):
  for selector in selectors:out.append([state,selector,0,0,1,0,0,1])
 return out

def main():
 begin=time.monotonic();native=ROOT/'driver_reimplementation/native';args=['/usr/bin/cc','-std=c11','-Wall','-Wextra','-Werror','-O2','-shared','-fPIC','-I'+str(native),*[str(native/(n+'.c')) for n in ('twain_core','twain_scan_settings','twain_dib','twain_file')],str(ROOT/'test_twain_palette8.c'),'-o',str(HERE/'palette8-reference.dylib')]
 r=subprocess.run(args,capture_output=True,timeout=45)
 for n in ('stdout','stderr'):(HERE/('reference-compile.'+n)).write_bytes(getattr(r,n))
 assert not r.returncode and not r.stderr,r.stderr.decode();lib=C.CDLL(str(HERE/'palette8-reference.dylib'));lib.palette8_reference_run.argtypes=[C.c_uint32]*8+[C.c_void_p];lib.palette8_reference_run.restype=C.c_uint32
 model=Original();vectors=bytearray();records=cases();buffer=(C.c_ubyte*5172)()
 for i,case in enumerate(records):
  expected,body=model.run(case);got=lib.palette8_reference_run(*case,buffer);assert (got,bytes(buffer))==(expected,body),(i,case,got,expected,next((n for n,(a,b) in enumerate(zip(buffer,body)) if a!=b),None));vectors.extend(struct.pack('<I',expected)+body)
 (HERE/'cases.json').write_text(json.dumps(records,indent=2)+'\n');(HERE/'original-vectors.bin').write_bytes(vectors)
 (HERE/'original-sources.json').write_text(json.dumps([dict(path=SOURCE,bytes=len((ROOT/SOURCE).read_bytes()),sha256=SHA)],indent=2)+'\n')
 result=dict(result='PASS-acquired-DS_Entry-palette8-dispatch-selection-and-conversion-with-explicit-metadata-fixtures',cases=len(records),bytes=len(vectors),sha256=hashlib.sha256(vectors).hexdigest(),original_calls=model.calls,substitutions=model.stats,compile_argv=args,seconds=time.monotonic()-begin,unicorn_version=unicorn.__version__,state_checks_and_side_effects_executed=True,Index_preservation_executed=True,foreign_owner_executed=True,unsupported_messages_CC0_executed=True,zero_cache_before_EnableDS=True,SDK_InitializePalette_executed=False,GDI_executed=False,preview_pixels_read=False,Windows_execution=False,physical_scan=False,driver_complete=False)
 (HERE/'original-reference-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
