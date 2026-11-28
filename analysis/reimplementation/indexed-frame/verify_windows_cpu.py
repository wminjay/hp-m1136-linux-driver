"""Own composed PE helper exports, private ABI/FP and full-frame checks."""
from pathlib import Path
import hashlib,importlib.util,json,struct
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('frame_cpu_base',HERE.parent/'adaptive-palette/cpu_adaptive.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
class CPU(base.CPU):
 def call(self,name,args):
  m=self.mu;m.reg_write(X.UC_X86_REG_FPCW,0x27f);m.reg_write(X.UC_X86_REG_FPSW,0);m.reg_write(X.UC_X86_REG_FPTAG,0xffff);m.reg_write(X.UC_X86_REG_MXCSR,0x1f80);result=super().call(name,args);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&~63==0x1f80;return result
EXPORTS={'si_convert_workspace','si_convert','si_enlarge_workspace','si_enlarge'}
def main():
 cases=json.loads((HERE/'cases.json').read_bytes());ref=(HERE/'original-frame-vectors.bin').read_bytes();palettes={p['name']:struct.pack('<I',p['count'])+bytes.fromhex(p['colors'])+bytes(1024-4*p['count']) for p in json.loads((HERE/'palettes.json').read_bytes())};results=[];colors=bytes(v for i in range(256) for v in ((i*69+91)&255,(i*43+52)&255,(i*17+13)&255,0))
 for arch in ('x86','x64'):
  A=lambda n:n+(0x123400000000 if arch=='x64' else 0)
  path=HERE/'windows'/('frame-'+arch)/'m1136_indexed_frame_partial.dll';pe=pefile.PE(str(path));assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}==EXPORTS;cpu=CPU(path,arch);m=cpu.mu
  if arch=='x64':m.mem_map(A(0x20000000),0x800000)
  vectors=bytearray();calls=0;in_place=0
  for i,c in enumerate(cases):
   (HERE/'CPU-progress.json').write_text(json.dumps(dict(arch=arch,index=i))+'\n');source=bytes.fromhex(c['input']);m.mem_write(A(0x20100000),source+b'\xa5'*16);n=c['workspace_bytes'];m.mem_write(A(0x20200000),b'\xa5'*(n+32));m.mem_write(A(0x20500000),b'\xa5'*(c['output_bytes']+32));out=A(0x20500010);work=A(0x20200010)
   if c['kind']=='convert':
    system=struct.pack('<I',c['reserved'])+colors;m.mem_write(A(0x20191000),system);assert not cpu.call('si_convert_workspace',[c['width'],A(0x20193000)]);args=[A(0x20100000),len(source),c['width'],c['height'],c['stride'],c['selector'],A(0x20191000),out,c['output_bytes'],A(0x20190000),work,n];assert not cpu.call('si_convert',args);assert bytes(m.mem_read(A(0x20191000),len(system)))==system
   else:
    palette=palettes[c['palette']];m.mem_write(A(0x20190000),palette);fmt='<QQ6IH6x' if arch=='x64' else '<II6IH2x';page=struct.pack(fmt,A(0x20100000),0,len(source),c['sw'],c['sh'],c['stride'],150,150,3);m.mem_write(A(0x20192000),page);assert not cpu.call('si_enlarge_workspace',[c['sw'],c['dw'],A(0x20193000)]);args=[A(0x20192000),A(0x20190000),c['dw'],c['dh'],out,c['output_bytes'],work,n];assert not cpu.call('si_enlarge',args);assert bytes(m.mem_read(A(0x20192000),len(page)))==page and bytes(m.mem_read(A(0x20190000),1028))==palette
   calls+=2;assert struct.unpack('<I',m.mem_read(A(0x20193000),4))[0]==n;errors=bytes(m.mem_read(work+c['error_offset_in_work'],c['error_bytes'])) if c['error_bytes'] else b'';actual=bytes(m.mem_read(A(0x20190000),1028))+bytes(m.mem_read(out,c['output_bytes']))+errors;assert actual==ref[c['offset']:c['offset']+c['bytes']],(arch,i,c);vectors.extend(actual);assert bytes(m.mem_read(A(0x20100000),len(source)+16))==source+b'\xa5'*16 and bytes(m.mem_read(out-16,16))==bytes(m.mem_read(out+c['output_bytes'],16))==bytes(m.mem_read(work-16,16))==bytes(m.mem_read(work+n,16))==b'\xa5'*16
   if c['kind']=='convert':
    args[7]=args[0];assert not cpu.call('si_convert',args);calls+=1;in_place+=1;assert bytes(m.mem_read(args[0],c['output_bytes']))==actual[1028:1028+c['output_bytes']] and bytes(m.mem_read(args[0]+c['output_bytes'],len(source)-c['output_bytes']+16))==source[c['output_bytes']:]+b'\xa5'*16 and bytes(m.mem_read(A(0x20190000),1028))==actual[:1028]
  assert bytes(vectors)==ref;(HERE/('windows-'+arch+'-vectors.bin')).write_bytes(vectors);results.append(dict(arch=arch,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),calls=calls,cases=len(cases),in_place_frames=in_place,exports=sorted(EXPORTS),vector_sha256=hashlib.sha256(vectors).hexdigest(),nonvolatile_integer_and_XMM_registers_preserved=True,x64_integer_seeds_full_width=True,x64_high_address_buffers=arch=='x64',stack_cleanup_checked=True,source_system_palette_and_page_immutable=True,output_and_workspace_guards_intact=True,x87_control_word='0x027f',MXCSR_control='0x1f80',CPU_emulation=True,Windows_execution=False))
 result=dict(result='PASS-own-indexed-frame-x86-x64-CPU-private-ABI-and-FP',builds=results,original_SDK_ABI=False,Windows_execution=False,driver_complete=False);(HERE/'windows-CPU-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
