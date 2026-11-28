"""Own import-free DLL CPU and private calling convention checks, no OS."""
from pathlib import Path
import hashlib,importlib.util,json,struct
import pefile
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('own_indexed_cpu',HERE/'cpu_adaptive.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module);CPU=module.CPU
EXPORTS={'qa_palette_workspace','qa_palette_build'}
def main():
 profiles={c['name']:c for c in json.loads((HERE/'profiles.json').read_bytes())};cases=json.loads((HERE/'cases.json').read_bytes());ref=(HERE/'original-adaptive-vectors.bin').read_bytes();results=[]
 colors=bytes(v for i in range(256) for v in ((i*69+91)&255,(i*43+52)&255,(i*17+13)&255,0))
 for arch in ('x86','x64'):
  A=lambda n:n+(0x123400000000 if arch=='x64' else 0)
  path=HERE/'windows'/('adaptive-'+arch)/'m1136_adaptive_partial.dll';pe=pefile.PE(str(path));assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}==EXPORTS;cpu=CPU(path,arch);m=cpu.mu
  if arch=='x64':m.mem_map(A(0x20000000),0x800000)
  calls=1;vectors=bytearray();assert not cpu.call('qa_palette_workspace',[A(0x201a0000)]);size=struct.unpack('<I',m.mem_read(A(0x201a0000),4))[0];assert size==2099204
  for i,c in enumerate(cases):
   (HERE/'CPU-progress.json').write_text(json.dumps(dict(arch=arch,index=i,case=c))+'\n');p=profiles[c['profile']];source=bytes.fromhex(p['input']);system=struct.pack('<I',c['reserved'])+colors;m.mem_write(A(0x20100000),source+b'\xa5'*16);m.mem_write(A(0x20190000),system);m.mem_write(A(0x20500000),b'\xa5'*(132108+32))
   assert not cpu.call('qa_palette_build',[A(0x20100000),len(source),p['width'],p['height'],p['stride'],c['maximum'],c['fast'],A(0x20190000),A(0x20500010),A(0x20200000),size]),(arch,c);calls+=1;raw=bytes(m.mem_read(A(0x20500010),132108));assert raw==ref[c['offset']:c['offset']+c['bytes']] and bytes(m.mem_read(A(0x20100000),len(source)+16))==source+b'\xa5'*16 and bytes(m.mem_read(A(0x20190000),len(system)))==system and bytes(m.mem_read(A(0x20500000),16))==bytes(m.mem_read(A(0x20500010)+132108,16))==b'\xa5'*16;vectors.extend(raw)
  assert bytes(vectors)==ref;(HERE/('windows-'+arch+'-vectors.bin')).write_bytes(vectors);results.append(dict(arch=arch,bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest(),calls=calls,exports=sorted(EXPORTS),cases=len(cases),vector_sha256=hashlib.sha256(vectors).hexdigest(),nonvolatile_integer_and_XMM_registers_preserved=True,x64_integer_seeds_full_width=True,x64_high_address_buffers=arch=='x64',stack_cleanup_checked=True,source_and_system_immutable=True,output_guards_intact=True,CPU_emulation=True,Windows_execution=False))
 result=dict(result='PASS-own-adaptive-x86-x64-CPU-and-private-ABI',builds=results,original_SDK_ABI=False,Windows_execution=False,driver_complete=False);(HERE/'windows-CPU-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
