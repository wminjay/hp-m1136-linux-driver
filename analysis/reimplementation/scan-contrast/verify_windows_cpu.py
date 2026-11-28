"""Own import-free x86/x64 DLL CPU/ABI checks; no Windows execution."""
from pathlib import Path
import hashlib,json,struct
import pefile,unicorn
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent
class CPU:
 def __init__(self,path,arch):
  self.x64=arch=='x64';self.mu=m=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_64 if self.x64 else unicorn.UC_MODE_32);p=pefile.PE(data=path.read_bytes());base=p.OPTIONAL_HEADER.ImageBase;m.mem_map(base,(p.OPTIONAL_HEADER.SizeOfImage+4095)&~4095);m.mem_write(base,p.get_memory_mapped_image());m.mem_map(0x20000000,0x800000);m.mem_map(0x30000000,0x1000);self.exports={s.name.decode():base+s.address for s in p.DIRECTORY_ENTRY_EXPORT.symbols};section=next(s for s in p.sections if s.Name.rstrip(b'\0')==b'.text');self.lo=base+section.VirtualAddress;self.hi=self.lo+section.Misc_VirtualSize;self.outside=[];m.hook_add(unicorn.UC_HOOK_BLOCK,self.guard)
 def guard(self,m,a,size,_):
  if not self.lo<=a<self.hi:self.outside.append(hex(a));m.emu_stop()
 def call(self,name,args):
  m=self.mu;self.outside=[]
  if self.x64:
   sp=0x20008008;m.reg_write(X.UC_X86_REG_RSP,sp);m.mem_write(sp,struct.pack('<Q',0x30000000)+bytes(32)+struct.pack('<'+'Q'*max(0,len(args)-4),*args[4:]));regs=(X.UC_X86_REG_RCX,X.UC_X86_REG_RDX,X.UC_X86_REG_R8,X.UC_X86_REG_R9)
   for reg,value in zip(regs,args):m.reg_write(reg,value&0xffffffffffffffff)
   saved=(X.UC_X86_REG_RBX,X.UC_X86_REG_RBP,X.UC_X86_REG_RSI,X.UC_X86_REG_RDI,X.UC_X86_REG_R12,X.UC_X86_REG_R13,X.UC_X86_REG_R14,X.UC_X86_REG_R15);spreg=X.UC_X86_REG_RSP;ip=X.UC_X86_REG_RIP;unit=8
  else:
   sp=0x20008000;m.reg_write(X.UC_X86_REG_ESP,sp);m.mem_write(sp,struct.pack('<'+'I'*(len(args)+1),0x30000000,*(a&0xffffffff for a in args)));saved=(X.UC_X86_REG_EBX,X.UC_X86_REG_EBP,X.UC_X86_REG_ESI,X.UC_X86_REG_EDI);spreg=X.UC_X86_REG_ESP;ip=X.UC_X86_REG_EIP;unit=4
  for i,reg in enumerate(saved):m.reg_write(reg,0x12345000+i)
  if self.x64:
   for reg in range(X.UC_X86_REG_XMM6,X.UC_X86_REG_XMM15+1):m.reg_write(reg,0xabcdef01234567899876543210fedcba)
  m.reg_write(X.UC_X86_REG_EFLAGS,2);m.emu_start(self.exports[name],0x30000000,timeout=20000000,count=20000000)
  assert not self.outside and m.reg_read(ip)==0x30000000 and m.reg_read(spreg)==sp+unit,(name,self.outside,hex(m.reg_read(ip)))
  for i,reg in enumerate(saved):assert m.reg_read(reg)==0x12345000+i,(name,reg)
  if self.x64:
   for reg in range(X.UC_X86_REG_XMM6,X.UC_X86_REG_XMM15+1):assert m.reg_read(reg)==0xabcdef01234567899876543210fedcba,(name,reg)
  return m.reg_read(X.UC_X86_REG_EAX)&65535

def main():
 cases=json.loads((HERE/'lut-cases.json').read_bytes());palettes=json.loads((HERE/'palette-cases.json').read_bytes());raw=(HERE/'original-luts.bin').read_bytes();rows=[]
 for b in json.loads((HERE/'windows-results.json').read_bytes()):
  path=HERE/'windows'/b['arch']/'m1136_contrast_partial.dll';cpu=CPU(path,b['arch']);m=cpu.mu;vectors=bytearray();palette_vectors=bytearray();scalar_calls=0
  for c in cases:
   n=c['entries'];assert not cpu.call('sc_contrast_table',[c['contrast'],n,0x20100000,n])
   if c['signed']:assert not cpu.call('sc_signed_lut',[0x20100000,n,n])
   got=bytes(m.mem_read(0x20100000,n*4));expected=raw[c['offset']:c['offset']+c['bytes']];assert got==expected,(b['arch'],c);vectors.extend(got)
   if n in (256,4096,65536) and c['contrast'] in (-1000,-683,0,683,1000) and c['control_word']=='0x27f':
    values=struct.unpack('<'+'I'*n,expected);unit=1 if n==256 else 2;source=bytes(range(256)) if unit==1 else struct.pack('<'+'H'*n,*range(n));wanted=bytes(values) if unit==1 else struct.pack('<'+'H'*n,*values)
    m.mem_write(0x20300000,source);m.mem_write(0x20200000,bytes([0xa5])*(len(source)+16));assert not cpu.call('sc_remap8' if unit==1 else 'sc_remap16',[0x20300000,n,0x20100000,n,0x20200000,len(source)]);assert bytes(m.mem_read(0x20200000,len(source)+16))==wanted+bytes([0xa5])*16
    assert not cpu.call('sc_remap8' if unit==1 else 'sc_remap16',[0x20300000,n,0x20100000,n,0x20300000,len(source)]) and bytes(m.mem_read(0x20300000,len(source)))==wanted;scalar_calls+=2
  for c in palettes:
   table=cases[c['contrast']+1000];m.mem_write(0x20100000,raw[table['offset']:table['offset']+table['bytes']]);source=bytes.fromhex(c['input']);wanted=bytes.fromhex(c['output']);m.mem_write(0x20300000,source);m.mem_write(0x20200000,bytes([0xa5])*(len(source)+16));assert not cpu.call('sc_remap_palette4',[0x20300000,c['colors'],0x20100000,c['channel'],0x20200000,len(source)]);assert bytes(m.mem_read(0x20200000,len(source)+16))==wanted+bytes([0xa5])*16
   assert not cpu.call('sc_remap_palette4',[0x20300000,c['colors'],0x20100000,c['channel'],0x20300000,len(source)]) and bytes(m.mem_read(0x20300000,len(source)))==wanted;palette_vectors.extend(wanted)
  assert bytes(vectors)==raw and bytes(palette_vectors)==(HERE/'original-palettes.bin').read_bytes()
  m.mem_write(0x20100000,bytes([0xa5])*1024);assert cpu.call('sc_contrast_table',[1001,256,0x20100000,256])==10 and bytes(m.mem_read(0x20100000,1024))==bytes([0xa5])*1024
  (HERE/('windows-'+b['arch']+'-LUT-vectors.bin')).write_bytes(vectors);(HERE/('windows-'+b['arch']+'-palette-vectors.bin')).write_bytes(palette_vectors)
  rows.append(dict(arch=b['arch'],sha256=b['sha256'],LUT_tables=len(cases),LUT_sha256=hashlib.sha256(vectors).hexdigest(),palette_cases=len(palettes),palette_calls=2*len(palettes),palette_sha256=hashlib.sha256(palette_vectors).hexdigest(),scalar_calls=scalar_calls,CPU_emulation=True,nonvolatile_registers_preserved=True,Windows_execution=False))
 result=dict(result='PASS-own-x86-x64-contrast-remap-CPU-and-ABI',builds=rows,original_SDK_ABI=False,Windows_execution=False,driver_complete=False);(HERE/'windows-CPU-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
