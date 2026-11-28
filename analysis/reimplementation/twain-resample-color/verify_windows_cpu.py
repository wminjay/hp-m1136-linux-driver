"""Run only pure exported arithmetic from our generated PE code in Unicorn.

No Windows process, PE OS loader, imports, DLL initialization or device API.
This is CPU/structure evidence and does not constitute Windows acceptance.
"""
from pathlib import Path
import hashlib,json,struct,time
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
class Emulated:
 def __init__(self,path,arch):
  raw=path.read_bytes();pe=pefile.PE(data=raw);self.arch=arch;self.pe=pe;self.base=pe.OPTIONAL_HEADER.ImageBase
  assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[])
  self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_32 if arch=='x86' else unicorn.UC_MODE_64);m.mem_map(self.base,(pe.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(self.base,pe.get_memory_mapped_image());m.mem_map(0x20000000,0x400000);m.mem_map(0x30000000,0x1000)
  self.ranges=[(self.base+s.VirtualAddress,self.base+s.VirtualAddress+s.Misc_VirtualSize) for s in pe.sections if s.Characteristics&0x20000000];self.entries={e.name.decode():self.base+e.address for e in pe.DIRECTORY_ENTRY_EXPORT.symbols};assert len(self.entries)==14 and {'tw_scan_enlarge','tw_bw_dither_row','tw_color_swap24'}<=set(self.entries)
  self.outside=[];m.hook_add(unicorn.UC_HOOK_CODE,self.guard)
 def guard(self,m,a,size,_):
  if not any(lo<=a<hi for lo,hi in self.ranges):self.outside.append(hex(a));m.emu_stop()
 def run(self,name,args):
  m=self.mu;self.outside=[];m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80)
  if self.arch=='x86':
   m.reg_write(X.UC_X86_REG_ESP,0x20008000);m.mem_write(0x20008000,struct.pack('<'+'I'*(len(args)+1),0x30000000,*args));ip=X.UC_X86_REG_EIP
  else:
   m.reg_write(X.UC_X86_REG_RSP,0x20008008);m.mem_write(0x20008008,struct.pack('<5Q',0x30000000,0,0,0,0))
   for r,v in zip((X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9),args[:4]):m.reg_write(r,v)
   m.mem_write(0x20008030,struct.pack('<'+'Q'*len(args[4:]),*args[4:]));ip=X.UC_X86_REG_RIP
  m.emu_start(self.entries[name],0x30000000,timeout=10000000,count=10000000)
  assert not self.outside and m.reg_read(ip)==0x30000000,(name,self.outside,hex(m.reg_read(ip)));return m.reg_read(X.UC_X86_REG_EAX)
 def frame(self,case):
  sw,sh,dw,dh,pixel=(case[n] for n in ('sw','sh','dw','dh','pixel'));raw=bytes.fromhex(case['input']);m=self.mu;bits=(1,8,24)[pixel];logical=(sw*bits+7)//8;stride=(((sw+7)//8+3)&~3) if pixel==0 else sw*(1 if pixel==1 else 3)+2
  source=b''.join(raw[y*logical:(y+1)*logical]+bytes([0xe7])*(stride-logical) for y in range(sh));m.mem_write(0x20010000,source)
  layout=struct.pack('<'+('II' if self.arch=='x86' else 'QQ')+'6IH',0x20010000,0,len(source),sw,sh,stride,150,150,pixel);m.mem_write(0x20020000,layout+bytes(16))
  assert not self.run('tw_scan_enlarge_workspace',[sw,dw,pixel,0x20021000]);needed=struct.unpack('<I',m.mem_read(0x20021000,4))[0];assert needed<1024*1024
  assert not self.run('tw_scan_enlarge_output',[dw,dh,pixel,0x20021004,0x20021008]);target_stride,size=struct.unpack('<2I',m.mem_read(0x20021004,8))
  m.mem_write(0x20100000,bytes([0xa5])*(size+16));m.mem_write(0x20200000,bytes([0xa5])*(needed+16))
  assert not self.run('tw_scan_enlarge',[0x20020000,dw,dh,0x20100000,size,0x20200000,needed])
  assert bytes(m.mem_read(0x20100000+size,16))==bytes([0xa5])*16 and bytes(m.mem_read(0x20200000+needed,16))==bytes([0xa5])*16
  assert bytes(m.mem_read(0x20010000,len(source)))==source
  logical=(dw*bits+7)//8;out=b''.join(bytes(m.mem_read(0x20100000+y*target_stride,logical)) for y in range(dh))
  assert hashlib.sha256(out).hexdigest()==case['output_sha256'];return out

def main():
 start=time.monotonic();cases=json.loads((HERE/'scan-cases.json').read_text());rows=[]
 for arch in ('x86','x64'):
  path=HERE/'windows'/arch/'m1136_resample_partial.dll';test=Emulated(path,arch);vectors=bytearray()
  for case in cases:vectors.extend(test.frame(case))
  assert vectors==(HERE/'original-scan-vectors.bin').read_bytes();(HERE/('windows-'+arch+'-CPU-vectors.bin')).write_bytes(vectors)
  row=dict(arch=arch,path=str(path.relative_to(HERE)),bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),machine=hex(test.pe.FILE_HEADER.Machine),frames=len(cases),vector_bytes=len(vectors),vector_sha256=hashlib.sha256(vectors).hexdigest(),imports=[],Windows_execution=False,CPU_emulation=True)
  if arch=='x64':row['unwind_records']=len(test.pe.DIRECTORY_ENTRY_EXCEPTION)
  rows.append(row)
 result=dict(result='PASS-independent-x86-x64-three-format-CPU-and-layout',builds=rows,seconds=time.monotonic()-start,Windows_execution=False,physical_scan=False,driver_complete=False)
 (HERE/'windows-CPU-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
