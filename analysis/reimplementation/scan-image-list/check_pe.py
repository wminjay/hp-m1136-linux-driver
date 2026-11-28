"""Current x86/x64 private/bound image-list APIs and disposal callback ABI."""
from pathlib import Path
import datetime,hashlib,importlib.util,json,re,secrets,struct,subprocess
import pefile
from unicorn import x86_const as X
HERE=Path(__file__).resolve().parent;ROOT=HERE.parents[2]
LIBS='/opt/homebrew/Cellar/lld/23.1.6/lib:/opt/homebrew/Cellar/llvm/23.1.6/lib:/opt/homebrew/Cellar/z3/5.4.1/lib:/opt/homebrew/Cellar/xz/5.8.4/lib:/opt/homebrew/Cellar/lz4/1.11.1/lib'
def pin(raw):return dict(bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest())
def main():
    work=HERE/('PE-'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%d-%H%M%S')+'-'+secrets.token_hex(3));work.mkdir(mode=0o700)
    spec=importlib.util.spec_from_file_location('image_list_cpu_base',HERE.parent/'palette-quantize/cpu_indexed.py');engine=importlib.util.module_from_spec(spec);spec.loader.exec_module(engine)
    class CPU(engine.CPU):
        def guard(self,m,a,size,context):
            if a==0x30000900:
                sp=m.reg_read(X.UC_X86_REG_RSP if self.x64 else X.UC_X86_REG_ESP);unit=8 if self.x64 else 4
                if self.x64:ctx,image=m.reg_read(X.UC_X86_REG_RCX),m.reg_read(X.UC_X86_REG_RDX)
                else:ctx,image=struct.unpack('<2I',m.mem_read(sp+4,8))
                assert ctx==self.context and image>=self.extra and 0<image-self.extra<=0xffffffff
                self.disposed.append(image-self.extra);result=int(bool(self.fail_at and len(self.disposed)==self.fail_at));ret=struct.unpack('<Q' if self.x64 else '<I',m.mem_read(sp,unit))[0]
                m.reg_write(X.UC_X86_REG_EAX,result);m.reg_write(X.UC_X86_REG_RSP if self.x64 else X.UC_X86_REG_ESP,sp+unit);m.reg_write(X.UC_X86_REG_RIP if self.x64 else X.UC_X86_REG_EIP,ret);return
            super().guard(m,a,size,context)
    fixture='#include "scan_image_list.h"\nuint32_t sil_info(uint32_t *out){const uint32_t v[]={sizeof(struct sil_list),offsetof(struct sil_list,items),offsetof(struct sil_list,count),offsetof(struct sil_list,capacity),offsetof(struct sil_list,current),offsetof(struct sil_list,uncertain)};for(unsigned i=0;i<6;i++)out[i]=v[i];return 0;}\n'
    names=('sil_initialize','sil_add','sil_get','sil_first','sil_select','sil_pop','sil_reset');commands=[];rows=[];pins={}
    def run(label,args,folder,env=None):
        r=subprocess.run(args,cwd=folder,env=env,capture_output=True,timeout=120)
        for n in ('stdout','stderr'):(folder/(label+'.'+n)).write_bytes(getattr(r,n))
        commands.append(dict(label=label,argv=args,wait=r.returncode));assert not r.returncode and not r.stderr,(label,r.stderr.decode())
    cases=json.loads((HERE/'cases.json').read_bytes());gold=(HERE/'original-vectors.bin').read_bytes()
    for arch in ('x86','x64'):
        folder=work/arch;folder.mkdir(mode=0o700);x86=arch=='x86'
        for n in ('scan_image_list.c','scan_image_list.h'):
            raw=(ROOT/'driver_reimplementation/native'/n).read_bytes();(folder/n).write_bytes(raw);pins['driver_reimplementation/native/'+n]=pin(raw)['sha256']
        (folder/'fixture.c').write_text(fixture)
        flags=['/opt/homebrew/Cellar/llvm/20.1.2/bin/clang','--target='+('i686-pc-windows-msvc' if x86 else 'x86_64-pc-windows-msvc'),'-std=c11','-Wall','-Wextra','-Werror','-O2','-ffreestanding','-fno-builtin','-fno-stack-protector','-fno-ident',*(['-mno-sse','-mno-sse2'] if x86 else ['-fasynchronous-unwind-tables']),'-c']
        for stem in ('scan_image_list','fixture'):run('compile-'+stem,flags+[stem+'.c','-o',stem+'.obj'],folder)
        (folder/'list.def').write_text('LIBRARY m1136_image_list_private\nEXPORTS\n'+''.join('    '+n+'\n' for n in (*names,'sil_info')))
        run('link',['/opt/homebrew/Cellar/lld/23.1.6/bin/lld-link','/dll','/noentry','/nodefaultlib','/machine:'+arch,'/subsystem:windows,'+('5.01' if x86 else '6.00'),*(['/safeseh'] if x86 else ['/highentropyva']),'/dynamicbase','/nxcompat','/Brepro','/opt:ref','/opt:icf','/def:list.def','/out:image_list_private.dll','/implib:image_list_private.lib','scan_image_list.obj','fixture.obj'],folder,{'PATH':'/usr/bin:/bin','LANG':'C','LC_ALL':'C','DYLD_LIBRARY_PATH':LIBS})
        private=folder/'image_list_private.dll';assert not getattr(pefile.PE(data=private.read_bytes()),'DIRECTORY_ENTRY_IMPORT',[])
        info_cpu=CPU(private,arch);assert not info_cpu.call('sil_info',[0x20100000]);info=struct.unpack('<6I',info_cpu.mu.mem_read(0x20100000,24));size,items_offset,count_offset,capacity_offset,current_offset,uncertain_offset=info;assert size==(20 if x86 else 24)
        for artifact in ('private','bound'):
            path=private if artifact=='private' else HERE/'windows'/('capture-'+arch)/'m1136_twain_capture_partial.ds';cpu=CPU(path,arch);m=cpu.mu
            if artifact=='bound':
                table=(path.parent/'private-symbols.map').read_text()
                for n in names:
                    match=re.search(r'^\s+\w+:\w+\s+_?'+n+r'\s+([0-9a-fA-F]+)\s',table,re.M);assert match,n;cpu.exports[n]=int(match[1],16)
            extra=cpu.extra=0 if x86 else 0x123400000000;cpu.context=0x781136 if x86 else 0x8765432100781136;cpu.disposed=[];cpu.fail_at=0
            if extra:m.mem_map(0x20000000+extra,0x800000)
            base=0x20100010+extra;slots=base+4096;out=base+1024;unit=4 if x86 else 8;fmt='<I' if x86 else '<Q';calls=0;wire=bytearray();padding=None
            def store(p,raw,total=None):
                total=len(raw) if total is None else total;m.mem_write(p-16,b'\xa5'*(total+48));m.mem_write(p,bytes(raw))
            def check(p,raw):assert bytes(m.mem_read(p-16,len(raw)+48))==b'\xa5'*16+bytes(raw)+b'\xa5'*32
            def call(name,args):
                nonlocal calls
                calls+=1
                for reg,val in ((X.UC_X86_REG_FPCW,0x27f),(X.UC_X86_REG_FPSW,0),(X.UC_X86_REG_FPTAG,0xffff),(X.UC_X86_REG_MXCSR,0x1f80)):m.reg_write(reg,val)
                rc=cpu.call(name,args);assert m.reg_read(X.UC_X86_REG_FPCW)==0x27f and m.reg_read(X.UC_X86_REG_MXCSR)&0xffc0==0x1f80;return rc
            store(base,b'',size);store(slots,b'',64*unit)
            for index,r in enumerate(cases):
                cpu.disposed=[];op,arg=r['op'],r['arg'];result=0;store(out,struct.pack(fmt,extra+0xdeadbeef));ptr=extra+arg if arg else 0
                if op==0:cc=call('sil_initialize',[base,slots,64]);padding=bytes(m.mem_read(base,size))
                elif op==1:cc=call('sil_add',[base,ptr])
                elif op==2:cc=call('sil_get',[base,arg,out])
                elif op==3:cc=call('sil_first',[base,out])
                elif op==4:cc=call('sil_pop',[base,out])
                elif op in (5,7):cc=call('sil_reset',[base,0x30000900,cpu.context])
                elif op==6:cc=call('sil_select',[base,arg])
                else:raise AssertionError(op)
                if op in (2,3,4):
                    result=struct.unpack(fmt,m.mem_read(out,unit))[0];assert not result or extra<=result<=extra+0xffffffff;result=result-extra if result else 0;check(out,struct.pack(fmt,extra+result if result else 0))
                else:check(out,struct.pack(fmt,extra+0xdeadbeef))
                expected=gold[r['offset']:r['offset']+r['bytes']];wanted_cc,count,current,wanted_result,releases=struct.unpack_from('<IIiII',expected);assert (cc,result,len(cpu.disposed))==(wanted_cc,wanted_result,releases),(arch,artifact,index,cc,result,expected.hex())
                active=list(struct.unpack_from('<'+'I'*count,expected,20));wanted_release=list(struct.unpack_from('<'+'I'*releases,expected,20+4*count));assert cpu.disposed==wanted_release
                wanted=bytearray(padding);struct.pack_into(fmt,wanted,items_offset,slots);struct.pack_into('<II',wanted,count_offset,count,64);struct.pack_into('<iH',wanted,current_offset,current,0);check(base,wanted)
                wanted_slots=b''.join(struct.pack(fmt,extra+t if t else 0) for t in active)+bytes((64-count)*unit);check(slots,wanted_slots);wire.extend(expected)
            assert not call('sil_initialize',[base,slots,64])
            for token in (0x20050000,0x20051000,0x20052000):assert not call('sil_add',[base,extra+token])
            cpu.fail_at=2;cpu.disposed=[];assert call('sil_reset',[base,0x30000900,cpu.context])==5;assert cpu.disposed==[0x20050000,0x20051000]
            raw=bytes(m.mem_read(base,size));assert struct.unpack_from('<I',raw,count_offset)[0]==2 and struct.unpack_from('<i',raw,current_offset)[0]==-1 and struct.unpack_from('<H',raw,uncertain_offset)[0]==1
            for method,args in (('sil_reset',[base,0x30000900,cpu.context]),('sil_add',[base,extra+0x20053000]),('sil_get',[base,0,out]),('sil_select',[base,0]),('sil_pop',[base,out])):assert call(method,args)==5;check(base,raw);assert len(cpu.disposed)==2
            (work/(arch+'-'+artifact+'-vectors.bin')).write_bytes(wire);rows.append(dict(arch=arch,artifact=artifact,PE=pin(path.read_bytes()),calls=calls,cases=len(cases),list_bytes=size,vectors=pin(wire),full_width_list_storage_token_callback_context_and_output_pointers=True,disposal_callback_failures_quarantined=True,stack_nonvolatile_integer_XMM_FP_and_buffer_guards=True,OS_imports_executed=False))
    assert all(pin((ROOT/n).read_bytes())['sha256']==v for n,v in pins.items())
    result=dict(result='PASS-current-image-list-private-bound-PE-and-callback-CPU-ABI',rows=rows,calls=sum(r['calls'] for r in rows),source_pins=pins,commands=commands,fixture=pin(fixture.encode()),Windows_execution=False,original_full_vector_allocator_or_SDK_ABI_verified=False,USB_opened=False,driver_complete=False)
    (work/'result.json').write_text(json.dumps(result,indent=2)+'\n');print(json.dumps({k:v for k,v in result.items() if k not in ('rows','source_pins','commands')},indent=2));print(work)
if __name__=='__main__':main()
