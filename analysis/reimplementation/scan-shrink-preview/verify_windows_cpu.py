"""Own import-free preview exports and ABI checks; no Windows execution."""
from pathlib import Path
import hashlib,importlib.util,json,struct
import pefile
from make_vectors import records
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
spec=importlib.util.spec_from_file_location('preview_cpu_base',HERE.parent/'indexed-frame/verify_windows_cpu.py');base=importlib.util.module_from_spec(spec);spec.loader.exec_module(base)
EXPORTS={'ss_row8','ss_output','ss_workspace','ss_resize','tp_plan','tp_prepare'}
def main():
 cases=records();rows=[]
 for arch in ('x86','x64'):
  A=lambda n:n+(0x123400000000 if arch=='x64' else 0);path=HERE/('preview-'+arch)/'m1136_preview_partial.dll';pe=pefile.PE(str(path));assert not getattr(pe,'DIRECTORY_ENTRY_IMPORT',[]) and {s.name.decode() for s in pe.DIRECTORY_ENTRY_EXPORT.symbols}==EXPORTS;cpu=base.CPU(path,arch);m=cpu.mu
  if arch=='x64':m.mem_map(A(0x20000000),0x800000)
  calls=0;vectors=bytearray()
  for i,c in enumerate(cases):
   (HERE/'CPU-progress.json').write_text(json.dumps(dict(arch=arch,index=i))+'\n');kind,sw,sh,dw,dh,pixel=(c[n] for n in ('kind','sw','sh','dw','dh','pixel'));source=c['source'];expected=c['expected'];palette=struct.pack('<I',len(c['palette'])//4)+c['palette']+bytes(1024-len(c['palette']));m.mem_write(A(0x20190000),palette)
   def call(name,args):
    nonlocal calls
    calls+=1;return cpu.call(name,args)
   if kind==3:
    ew,eh=struct.unpack('<2I',expected)
    for pixel in range(4):
     m.mem_write(A(0x20193000),b'\xa5'*20);line=((ew+31)//32)*4 if pixel==0 else ew*(3 if pixel==2 else 1);valid=bool(ew and eh and line*eh<=64*1024*1024);cc=call('tp_plan',[sw,sh,dw,dh,pixel,A(0x20193000)]);assert cc==(0 if valid else 10),(arch,i,c,cc)
     if valid:assert struct.unpack('<4I',m.mem_read(A(0x20193000),16))==(ew,eh,line,line*eh)
     else:assert bytes(m.mem_read(A(0x20193000),20))==b'\xa5'*20
    actual=expected
   else:
    if kind==1:
     stride=0;output=len(expected);work=0;data=source
    else:
     line=(sw+7)//8 if pixel==0 else sw*(3 if pixel==2 else 1);stride=((line+3)&~3) if pixel==0 else line+5;data=b''.join(source[y*line:(y+1)*line]+b'\xe7'*(stride-line) for y in range(sh));fmt='<QQ6IH6x' if arch=='x64' else '<II6IH2x';page=struct.pack(fmt,A(0x20100000),0,len(data),sw,sh,stride,150,150,pixel);m.mem_write(A(0x20192000),page)
     if kind==2:
      assert not call('ss_output',[dw,dh,pixel,A(0x20193000),A(0x20193004)]);out_stride,output=struct.unpack('<2I',m.mem_read(A(0x20193000),8));assert not call('ss_workspace',[sw,dw,pixel,A(0x20193008)]);work=struct.unpack('<I',m.mem_read(A(0x20193008),4))[0];ow,oh=dw,dh
     else:
      assert not call('tp_plan',[sw,sh,dw,dh,pixel,A(0x20193000)]);ow,oh,out_stride,output,work=struct.unpack('<5I',m.mem_read(A(0x20193000),20))
    m.mem_write(A(0x20100000),data+b'\xa5'*32);m.mem_write(A(0x20500000),b'\xa5'*(output+32));m.mem_write(A(0x20200000),b'\xe7'*(work+32));out=A(0x20500010);workspace=A(0x20200010)
    if kind==1:assert not call('ss_row8',[A(0x20100000),sw,dw,pixel,out]);actual=bytes(m.mem_read(out,output))
    else:
     assert not call('ss_resize' if kind==2 else 'tp_prepare',[A(0x20192000),A(0x20190000) if pixel==3 else 0,dw,dh,out,output,workspace,work]);line=(ow+7)//8 if pixel==0 else out_stride;actual=b''.join(bytes(m.mem_read(out+y*out_stride,line)) for y in range(oh));assert bytes(m.mem_read(A(0x20192000),len(page)))==page
    assert actual==expected,(arch,i,c);assert bytes(m.mem_read(A(0x20100000),len(data)+32))==data+b'\xa5'*32;assert bytes(m.mem_read(out-16,16))==bytes(m.mem_read(out+output,16))==b'\xa5'*16;assert bytes(m.mem_read(workspace-16,16))==bytes(m.mem_read(workspace+work,16))==b'\xe7'*16;assert bytes(m.mem_read(A(0x20190000),len(palette)))==palette
   vectors.extend(actual)
  (HERE/('own-'+arch+'-vectors.bin')).write_bytes(vectors);rows.append(dict(arch=arch,calls=calls,records=len(cases),output_bytes=len(vectors),output_sha256=hashlib.sha256(vectors).hexdigest(),PE_bytes=path.stat().st_size,PE_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),imports=[],exports=sorted(EXPORTS),callee_registers_and_stack_preserved=True,x64_high_address_buffers=arch=='x64',source_page_palette_immutable=True,output_and_work_guards_intact=True,x87_control_word='0x027f',MXCSR_control='0x1f80',CPU_emulation=True,Windows_execution=False))
 assert rows[0]['output_sha256']==rows[1]['output_sha256'];result=dict(result='PASS-own-preview-x86-x64-instructions-and-private-ABI',builds=rows,original_SDK_ABI=False,Windows_execution=False,USB_opened=False,driver_complete=False);(HERE/'windows-CPU-results.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps(result,indent=2))
if __name__=='__main__':main()
